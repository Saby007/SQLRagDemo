"""
Network Connectivity Data Generator
====================================
Generates 100k+ rows of network/Wi-Fi telemetry data for SQL RAG.
Includes RSSI, DNS, Zscaler, driver info, and connectivity metrics.
"""

import json
import random
import uuid
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Dict, Any, List
import time

from schema import (
    CITIES, BUILDINGS, OFFICES, ZSCALER_DCS, SSIDS, WIFI_DRIVERS,
    CP_VERSIONS, LATEST_CP_VERSION, OS_BUILDS, RECOMMENDATIONS,
    NETWORK_TYPES, WIFI_FREQUENCIES, ROAMING_LEVELS, OVERALL_STATUSES,
    HEALTH_TRENDS, ZIA_STATES, OPERATING_SYSTEMS
)

# =============================================================================
# Configuration
# =============================================================================

DEFAULT_OUTPUT_FILE = "telemetry_100k.jsonl"
DEFAULT_ROW_COUNT = 100_000
BATCH_SIZE = 10_000

# City to Office/DC mapping for realistic data
CITY_OFFICE_MAP = {
    "New York": ["NYC-HQ", "NYC-Downtown"],
    "Los Angeles": ["LA-Main", "LA-Tech"],
    "Chicago": ["CHI-Loop"],
    "San Francisco": ["SF-Financial", "SF-Mission"],
    "Seattle": ["SEA-Redmond"],
    "Denver": ["DEN-Tech"],
    "Boston": ["BOS-Cambridge"],
    "Atlanta": ["ATL-Midtown"],
    "Mumbai": ["MUM-BKC"],
    "Bangalore": ["BLR-Whitefield"],
    "Hyderabad": ["HYD-Hitech"],
    "Chennai": ["CHN-OMR"],
    "Pune": ["MUM-BKC"],  # shares with Mumbai
    "London": ["LON-Canary"],
    "Manchester": ["MAN-Central"],
    "Dublin": ["DUB-IFSC"],
    "Paris": ["PAR-Defense"],
    "Berlin": ["BER-Mitte"],
    "Singapore": ["SIN-CBD"],
    "Tokyo": ["TYO-Shibuya"],
    "Sydney": ["SYD-CBD"],
    "Toronto": ["TOR-Downtown"],
    "Vancouver": ["VAN-Waterfront"],
    "Houston": ["ATL-Midtown"],  # Fallback
    "Phoenix": ["DEN-Tech"],  # Fallback
}

CITY_DC_MAP = {
    "New York": ["NYC-DC1", "NYC-DC2"],
    "Los Angeles": ["LA-DC1"],
    "Chicago": ["CHI-DC1"],
    "San Francisco": ["SF-DC1"],
    "Seattle": ["SF-DC1"],
    "Denver": ["CHI-DC1"],
    "Boston": ["NYC-DC1"],
    "Atlanta": ["NYC-DC1"],
    "Mumbai": ["MUM-DC1"],
    "Bangalore": ["BLR-DC1"],
    "Hyderabad": ["BLR-DC1"],
    "Chennai": ["BLR-DC1"],
    "Pune": ["MUM-DC1"],
    "London": ["LON-DC1", "LON-DC2"],
    "Manchester": ["LON-DC1"],
    "Dublin": ["LON-DC1"],
    "Paris": ["FRA-DC1"],
    "Berlin": ["FRA-DC1"],
    "Singapore": ["SIN-DC1"],
    "Tokyo": ["TYO-DC1"],
    "Sydney": ["SYD-DC1"],
    "Toronto": ["TOR-DC1"],
    "Vancouver": ["SF-DC1"],
    "Houston": ["CHI-DC1"],
    "Phoenix": ["LA-DC1"],
}

CITY_COORDS = {
    "New York": (40.7128, -74.0060),
    "Los Angeles": (34.0522, -118.2437),
    "Chicago": (41.8781, -87.6298),
    "Houston": (29.7604, -95.3698),
    "Phoenix": (33.4484, -112.0740),
    "San Francisco": (37.7749, -122.4194),
    "Seattle": (47.6062, -122.3321),
    "Denver": (39.7392, -104.9903),
    "Boston": (42.3601, -71.0589),
    "Atlanta": (33.7490, -84.3880),
    "Mumbai": (19.0760, 72.8777),
    "Bangalore": (12.9716, 77.5946),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
    "London": (51.5074, -0.1278),
    "Manchester": (53.4808, -2.2426),
    "Dublin": (53.3498, -6.2603),
    "Paris": (48.8566, 2.3522),
    "Berlin": (52.5200, 13.4050),
    "Singapore": (1.3521, 103.8198),
    "Tokyo": (35.6762, 139.6503),
    "Sydney": (-33.8688, 151.2093),
    "Toronto": (43.6532, -79.3832),
    "Vancouver": (49.2827, -123.1207),
}


# =============================================================================
# Helper Functions
# =============================================================================

def generate_device_name(device_num: int) -> str:
    """Generate realistic device name."""
    prefixes = ["YOURCOMPANY", "CORP", "WS", "LT", "PC"]
    prefix = random.choice(prefixes)
    return f"{prefix}-{device_num:05d}"


def generate_mac_address() -> str:
    """Generate MAC address for BSSID."""
    return ":".join([f"{random.randint(0, 255):02X}" for _ in range(6)])


def generate_timestamp(start_date: datetime, end_date: datetime) -> str:
    """Generate random timestamp within range."""
    delta = end_date - start_date
    random_seconds = random.randint(0, int(delta.total_seconds()))
    timestamp = start_date + timedelta(seconds=random_seconds)
    return timestamp.isoformat()


def get_rssi_quality(rssi: int) -> str:
    """Classify RSSI into quality categories."""
    if rssi >= -50:
        return "Excellent"
    elif rssi >= -60:
        return "Good"
    elif rssi >= -70:
        return "Fair"
    else:
        return "Poor"


# =============================================================================
# Record Generation
# =============================================================================

def generate_single_record(
    record_id: int,
    start_date: datetime,
    end_date: datetime
) -> Dict[str, Any]:
    """Generate a single network telemetry record."""
    
    # Location selection
    city = random.choice(CITIES)
    offices = CITY_OFFICE_MAP.get(city, OFFICES[:2])
    office = random.choice(offices)
    building = random.choice(BUILDINGS) if random.random() > 0.1 else None
    
    # Coordinates - 5% have invalid (0,0) coordinates
    if random.random() < 0.05:
        lat, lon = 0.0, 0.0
    else:
        base_lat, base_lon = CITY_COORDS.get(city, (0, 0))
        lat = base_lat + random.uniform(-0.05, 0.05)
        lon = base_lon + random.uniform(-0.05, 0.05)
    
    # Network type selection with realistic distribution
    network_type_weights = [0.45, 0.15, 0.25, 0.05, 0.02, 0.05, 0.03]
    network_type = random.choices(NETWORK_TYPES, weights=network_type_weights)[0]
    
    # Wi-Fi specific fields
    is_wireless = "Wireless" in network_type
    ssid = random.choice(SSIDS) if is_wireless else None
    bssid = generate_mac_address() if is_wireless else None
    
    # RSSI with realistic distribution (some poor signals)
    if is_wireless:
        rssi_base = random.choice([-45, -55, -60, -65, -70, -75, -80, -85])
        rssi = rssi_base + random.randint(-5, 5)
        rssi = max(-95, min(-25, rssi))  # Clamp
    else:
        rssi = None
    
    # Wi-Fi frequency - bias toward 5 GHz but some on 2.4 GHz
    if is_wireless:
        wifi_freq = random.choices(
            WIFI_FREQUENCIES, 
            weights=[0.25, 0.70, 0.05]  # 2.4 GHz, 5 GHz, 6 GHz
        )[0]
        wifi_channel = random.choice(
            [1, 6, 11] if wifi_freq == "2.4 GHz" else 
            [36, 40, 44, 48, 149, 153, 157, 161] if wifi_freq == "5 GHz" else
            [1, 5, 9, 13]
        )
    else:
        wifi_freq = None
        wifi_channel = None
    
    # Sticky AP - 15% have sticky AP issues
    sticky_ap = random.choices([0, 1, 3], weights=[0.85, 0.10, 0.05])[0]
    
    # Roaming aggressiveness
    roaming = random.choice(ROAMING_LEVELS) if is_wireless else None
    
    # Performance metrics
    # Web speed - some have poor speed despite good RSSI
    if rssi and rssi < -75:
        web_speed = random.uniform(0.5, 10)  # Poor signal = slow
    elif random.random() < 0.08:
        web_speed = random.uniform(0.5, 5)  # 8% have poor speed anyway
    else:
        web_speed = random.uniform(15, 200)
    
    # DNS metrics - 8% have high latency, 5% have failures
    if random.random() < 0.08:
        dns_latency = random.uniform(200, 2000)  # High latency
    else:
        dns_latency = random.uniform(5, 150)
    
    dns_fail = 1 if random.random() < 0.05 else 0
    
    # Network errors - 10% have frequent errors
    if random.random() < 0.10:
        inbound_errors = random.randint(100, 5000)
        outbound_errors = random.randint(50, 3000)
    else:
        inbound_errors = random.randint(0, 50)
        outbound_errors = random.randint(0, 30)
    
    packet_loss = random.uniform(0, 2) if random.random() > 0.1 else random.uniform(2, 15)
    
    # Zscaler / ZIA
    zia_state = random.choices(
        ZIA_STATES, 
        weights=[0.75, 0.10, 0.05, 0.05, 0.05]  # Mostly Active
    )[0]
    
    preferred_dc = random.choice(CITY_DC_MAP.get(city, ZSCALER_DCS[:2]))
    
    # ZIA City mismatch - 8% have mismatch
    if random.random() < 0.08 or zia_state != "Active":
        zia_city = None if random.random() < 0.5 else random.choice(CITIES)
        connected_dc = random.choice(ZSCALER_DCS) if zia_state == "Active" else None
    else:
        zia_city = city
        connected_dc = preferred_dc if random.random() > 0.15 else random.choice(ZSCALER_DCS)
    
    # Overall status determination
    issues = []
    if rssi and rssi < -70:
        issues.append("PoorSignal")
    if dns_fail == 1 or dns_latency > 200:
        issues.append("DNSIssue")
    if zia_state != "Active":
        issues.append("ZIAIssue")
    if inbound_errors > 100 or outbound_errors > 100:
        issues.append("ConnectivityIssue")
    if dns_latency > 500:
        issues.append("LatencyIssue")
    
    if issues:
        overall_status = random.choice(issues) if len(issues) > 1 else issues[0]
    else:
        overall_status = "Healthy"
    
    # Health trend
    if overall_status == "Healthy":
        health_trend = random.choices(
            HEALTH_TRENDS, 
            weights=[0.70, 0.05, 0.05, 0.10, 0.10]
        )[0]
    else:
        health_trend = random.choices(
            HEALTH_TRENDS,
            weights=[0.10, 0.40, 0.25, 0.10, 0.15]
        )[0]
    
    # Operating System
    os_name = random.choice(OPERATING_SYSTEMS)
    os_build = random.choice(OS_BUILDS.get(os_name, ["Unknown"]))
    
    # Driver info
    driver = random.choice(WIFI_DRIVERS)
    driver_name, driver_version, driver_date = driver
    # Mark older drivers as outdated
    driver_outdated = 1 if "2022" in driver_date or "2023-0" in driver_date else 0
    
    # CP Version
    cp_version = random.choice(CP_VERSIONS)
    
    # Timestamps
    timestamp = generate_timestamp(start_date, end_date)
    last_reboot = generate_timestamp(
        start_date - timedelta(days=30), 
        datetime.fromisoformat(timestamp.replace('Z', '+00:00') if timestamp.endswith('Z') else timestamp)
    )
    last_connected = timestamp if zia_state == "Active" else generate_timestamp(
        start_date,
        datetime.fromisoformat(timestamp.replace('Z', '+00:00') if timestamp.endswith('Z') else timestamp)
    )
    
    # Recommendations based on issues
    if overall_status != "Healthy" or driver_outdated == 1:
        recommendation = random.choice([r for r in RECOMMENDATIONS if r])
    else:
        recommendation = None
    
    # Device name - include some special ones for testing
    device_num = record_id + 1
    if device_num <= 200:
        device_name = f"Test{device_num}"  # Test1 through Test200
    else:
        device_name = generate_device_name(device_num)
    
    record = {
        # Primary keys
        "PartitionKey": city,
        "RowKey": str(uuid.uuid4()),
        
        # Device identification
        "DeviceName": device_name,
        "DeviceId": str(uuid.uuid4()),
        "UserName": f"user{random.randint(1, 5000)}@company.com",
        "OperatingSystem": os_name,
        "OSBuild": os_build,
        
        # Location
        "City": city,
        "Building": building,
        "Office": office,
        "Latitude": round(lat, 6),
        "Longitude": round(lon, 6),
        
        # Wi-Fi / Network Connection
        "NetworkType": network_type,
        "SSID": ssid,
        "BSSID": bssid,
        "RSSI": rssi,
        "WiFiFrequency": wifi_freq,
        "WiFiChannel": wifi_channel,
        "StickyAP": sticky_ap,
        "RoamingAggressiveness": roaming,
        
        # Network Performance
        "WebSpeedMbps": round(web_speed, 2),
        "DNSLatencyMs": round(dns_latency, 2),
        "DNSFail": dns_fail,
        "InboundErrors": inbound_errors,
        "OutboundErrors": outbound_errors,
        "PacketLossPercent": round(packet_loss, 2),
        
        # Zscaler / ZIA
        "ZIAState": zia_state,
        "ZIACity": zia_city,
        "ConnectedDC": connected_dc,
        "PreferredDC": preferred_dc,
        
        # Device Health
        "OverallStatus": overall_status,
        "HealthTrend": health_trend,
        
        # Driver Information
        "WiFiDriverName": driver_name,
        "WiFiDriverVersion": driver_version,
        "WiFiDriverDate": driver_date,
        "DriverOutdated": driver_outdated,
        "CPVersion": cp_version,
        "LatestCPVersion": LATEST_CP_VERSION,
        
        # Timestamps
        "Timestamp": timestamp,
        "LastRebootDate": last_reboot,
        "LastConnectedDate": last_connected,
        
        # Recommendations
        "Recommendations": recommendation
    }
    
    return record


def generate_batch(args) -> List[Dict[str, Any]]:
    """Generate a batch of records (for parallel processing)."""
    batch_id, count, start_date, end_date, seed = args
    random.seed(seed)
    
    records = []
    for i in range(count):
        record = generate_single_record(batch_id * BATCH_SIZE + i, start_date, end_date)
        records.append(record)
    
    return records


# =============================================================================
# Main Generation Functions
# =============================================================================

def generate_data_parallel(
    count: int,
    output_file: str,
    start_date: datetime,
    end_date: datetime,
    workers: int = 4
) -> None:
    """Generate data in parallel using multiple processes."""
    print(f"Generating {count:,} records using {workers} workers...")
    
    num_batches = (count + BATCH_SIZE - 1) // BATCH_SIZE
    batch_args = []
    
    remaining = count
    for batch_id in range(num_batches):
        batch_count = min(BATCH_SIZE, remaining)
        seed = random.randint(0, 2**32 - 1)
        batch_args.append((batch_id, batch_count, start_date, end_date, seed))
        remaining -= batch_count
    
    all_records = []
    completed = 0
    
    with ProcessPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(generate_batch, args): args[0] for args in batch_args}
        
        for future in as_completed(futures):
            batch_records = future.result()
            all_records.extend(batch_records)
            completed += len(batch_records)
            print(f"  Generated {completed:,} / {count:,} records...")
    
    print(f"Writing {len(all_records):,} records to {output_file}...")
    with open(output_file, "w", encoding="utf-8") as f:
        for record in all_records:
            f.write(json.dumps(record) + "\n")
    
    print(f"Saved to {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate network connectivity telemetry data"
    )
    parser.add_argument("-n", "--count", type=int, default=DEFAULT_ROW_COUNT,
                        help=f"Number of records (default: {DEFAULT_ROW_COUNT:,})")
    parser.add_argument("-o", "--output", type=str, default=DEFAULT_OUTPUT_FILE,
                        help=f"Output file (default: {DEFAULT_OUTPUT_FILE})")
    parser.add_argument("-w", "--workers", type=int, default=4,
                        help="Parallel workers (default: 4)")
    parser.add_argument("--days", type=int, default=30,
                        help="Days of data (default: 30)")
    
    args = parser.parse_args()
    
    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=args.days)
    
    print("="*60)
    print("Network Connectivity Data Generator")
    print("="*60)
    print(f"Records: {args.count:,}")
    print(f"Output: {args.output}")
    print(f"Date range: {start_date.date()} to {end_date.date()}")
    print()
    
    start_time = time.time()
    generate_data_parallel(args.count, args.output, start_date, end_date, args.workers)
    elapsed = time.time() - start_time
    
    file_size = Path(args.output).stat().st_size / (1024 * 1024)
    
    print()
    print("="*60)
    print(f"Completed in {elapsed:.2f} seconds")
    print(f"File size: {file_size:.2f} MB")
    print(f"Rate: {args.count / elapsed:,.0f} records/second")
    print("="*60)


if __name__ == "__main__":
    main()
