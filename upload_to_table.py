"""
Bulk Upload to Azure Table Storage
===================================
Efficiently uploads 100k+ records using batch transactions.
Azure Table Storage supports batches of 100 entities with same PartitionKey.
"""

import json
import os
import asyncio
import argparse
import time
from pathlib import Path
from typing import Dict, Any, List
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from azure.data.tables import TableServiceClient, TableClient, TableTransactionError
from azure.core.exceptions import ResourceExistsError
from azure.identity import AzureCliCredential, DefaultAzureCredential

# =============================================================================
# Configuration
# =============================================================================

DEFAULT_INPUT_FILE = "telemetry_100k.jsonl"
DEFAULT_TABLE_NAME = "TelemetrySQLRAG"
DEFAULT_STORAGE_ACCOUNT = os.getenv("STORAGE_ACCOUNT", "your-storage-account")
BATCH_SIZE = 100  # Azure Table max batch size


# =============================================================================
# Azure Table Client Setup
# =============================================================================

def get_table_client_conn_string(
    connection_string: str,
    table_name: str
) -> TableClient:
    """Get table client using connection string."""
    service = TableServiceClient.from_connection_string(connection_string)
    try:
        service.create_table(table_name)
        print(f"Created table: {table_name}")
    except ResourceExistsError:
        print(f"Table exists: {table_name}")
    
    return service.get_table_client(table_name)


def get_table_client_identity(
    account_name: str,
    table_name: str
) -> TableClient:
    """Get table client using Managed Identity / Azure CLI credentials."""
    # Use AzureCliCredential specifically for better token handling
    try:
        credential = AzureCliCredential()
    except Exception:
        credential = DefaultAzureCredential()
    
    endpoint = f"https://{account_name}.table.core.windows.net"
    
    service = TableServiceClient(endpoint=endpoint, credential=credential)
    try:
        service.create_table(table_name)
        print(f"Created table: {table_name}")
    except ResourceExistsError:
        print(f"Table exists: {table_name}")
    
    return service.get_table_client(table_name)


# =============================================================================
# Data Loading
# =============================================================================

def load_data_from_jsonl(filepath: str) -> List[Dict[str, Any]]:
    """Load records from JSONL file."""
    records = []
    print(f"Loading data from {filepath}...")
    
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    
    print(f"Loaded {len(records):,} records")
    return records


def group_by_partition(records: List[Dict]) -> Dict[str, List[Dict]]:
    """Group records by PartitionKey for batch operations."""
    groups = defaultdict(list)
    for record in records:
        pk = record.get("PartitionKey", "default")
        groups[pk].append(record)
    
    print(f"Records grouped into {len(groups)} partitions")
    return dict(groups)


# =============================================================================
# Batch Upload Functions
# =============================================================================

def upload_batch(
    table_client: TableClient,
    entities: List[Dict],
    partition_key: str
) -> int:
    """Upload a single batch of entities (max 100, same PartitionKey)."""
    try:
        operations = [("upsert", entity) for entity in entities]
        table_client.submit_transaction(operations)
        return len(entities)
    except TableTransactionError as e:
        print(f"Batch error for partition {partition_key}: {e}")
        # Fall back to individual inserts
        success_count = 0
        for entity in entities:
            try:
                table_client.upsert_entity(entity)
                success_count += 1
            except Exception as ex:
                print(f"  Single entity error: {ex}")
        return success_count


def upload_partition(
    table_client: TableClient,
    partition_key: str,
    entities: List[Dict]
) -> int:
    """Upload all entities for a single partition in batches."""
    total_uploaded = 0
    
    for i in range(0, len(entities), BATCH_SIZE):
        batch = entities[i:i + BATCH_SIZE]
        uploaded = upload_batch(table_client, batch, partition_key)
        total_uploaded += uploaded
    
    return total_uploaded


def upload_all_sequential(
    table_client: TableClient,
    records: List[Dict]
) -> int:
    """Upload all records sequentially by partition."""
    grouped = group_by_partition(records)
    total_uploaded = 0
    
    for i, (partition_key, entities) in enumerate(grouped.items()):
        uploaded = upload_partition(table_client, partition_key, entities)
        total_uploaded += uploaded
        print(f"  Partition {i+1}/{len(grouped)} ({partition_key}): {uploaded:,} records uploaded")
    
    return total_uploaded


def upload_partition_wrapper(args):
    """Wrapper for parallel upload."""
    table_client, partition_key, entities = args
    return upload_partition(table_client, partition_key, entities)


def upload_all_parallel(
    table_client: TableClient,
    records: List[Dict],
    workers: int = 4
) -> int:
    """Upload all records in parallel by partition."""
    grouped = group_by_partition(records)
    total_uploaded = 0
    completed_partitions = 0
    
    # Prepare arguments for parallel execution
    upload_args = [
        (table_client, pk, entities)
        for pk, entities in grouped.items()
    ]
    
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(upload_partition_wrapper, args): args[1] for args in upload_args}
        
        for future in futures:
            partition_key = futures[future]
            try:
                uploaded = future.result()
                total_uploaded += uploaded
                completed_partitions += 1
                if completed_partitions % 2 == 0 or completed_partitions == len(grouped):
                    print(f"  Progress: {completed_partitions}/{len(grouped)} partitions, {total_uploaded:,} records")
            except Exception as e:
                print(f"Error uploading partition {partition_key}: {e}")
    
    return total_uploaded


# =============================================================================
# Main
# =============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Upload telemetry data to Azure Table Storage"
    )
    parser.add_argument(
        "-i", "--input",
        type=str,
        default=DEFAULT_INPUT_FILE,
        help=f"Input JSONL file (default: {DEFAULT_INPUT_FILE})"
    )
    parser.add_argument(
        "-t", "--table",
        type=str,
        default=DEFAULT_TABLE_NAME,
        help=f"Azure Table name (default: {DEFAULT_TABLE_NAME})"
    )
    parser.add_argument(
        "-a", "--account",
        type=str,
        default=DEFAULT_STORAGE_ACCOUNT,
        help=f"Storage account name (default: {DEFAULT_STORAGE_ACCOUNT})"
    )
    parser.add_argument(
        "-c", "--connection-string",
        type=str,
        default=None,
        help="Connection string (optional, uses Managed Identity if not provided)"
    )
    parser.add_argument(
        "-w", "--workers",
        type=int,
        default=4,
        help="Number of parallel workers (default: 4)"
    )
    parser.add_argument(
        "--sequential",
        action="store_true",
        help="Use sequential upload (slower but more reliable)"
    )
    
    args = parser.parse_args()
    
    # Validate input file
    if not Path(args.input).exists():
        print(f"Error: Input file not found: {args.input}")
        print("Run 'python generate_data.py' first to generate test data.")
        return
    
    print("="*60)
    print("Azure Table Storage Bulk Upload")
    print("="*60)
    print(f"Input file: {args.input}")
    print(f"Table name: {args.table}")
    print(f"Storage account: {args.account}")
    print()
    
    # Get table client
    if args.connection_string:
        print("Using connection string authentication...")
        table_client = get_table_client_conn_string(args.connection_string, args.table)
    else:
        print("Using Azure Identity authentication...")
        table_client = get_table_client_identity(args.account, args.table)
    
    # Load data
    records = load_data_from_jsonl(args.input)
    
    # Upload
    print()
    print("Starting upload...")
    start_time = time.time()
    
    if args.sequential:
        total_uploaded = upload_all_sequential(table_client, records)
    else:
        total_uploaded = upload_all_parallel(table_client, records, args.workers)
    
    elapsed = time.time() - start_time
    
    print()
    print("="*60)
    print(f"Upload completed in {elapsed:.2f} seconds")
    print(f"Records uploaded: {total_uploaded:,}")
    print(f"Rate: {total_uploaded / elapsed:,.0f} records/second")
    print("="*60)


if __name__ == "__main__":
    main()
