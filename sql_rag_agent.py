"""
SQL RAG Agent - Core Implementation
====================================
Uses Microsoft Agent Framework SDK for Text-to-SQL RAG.

Flow:
1. Load data from Azure Table Storage into DataFrame (or DuckDB)
2. User question -> LLM generates SQL query
3. Execute SQL on DataFrame
4. LLM formats results as natural language response

Supports two backends:
- pandas: In-memory, good for < 500k rows
- duckdb: On-disk, good for larger datasets
"""

import os
import json
import asyncio
import pandas as pd
from typing import Annotated, Optional, Dict, Any, List
from dataclasses import dataclass
from enum import Enum

import duckdb
from azure.data.tables import TableServiceClient
from azure.identity import DefaultAzureCredential, AzureCliCredential, get_bearer_token_provider
from openai import AzureOpenAI

from schema import TELEMETRY_SCHEMA

# =============================================================================
# Configuration
# =============================================================================

@dataclass
class Config:
    """Configuration for SQL RAG Agent."""
    # Azure Storage
    storage_account: str = os.getenv("STORAGE_ACCOUNT", "your-storage-account")
    table_name: str = "TelemetrySQLRAG"
    connection_string: Optional[str] = None
    
    # Azure OpenAI - East US 2
    openai_endpoint: str = os.getenv("OPENAI_ENDPOINT", "https://your-aoai-resource.openai.azure.com/")
    chat_model: str = "gpt-4.1"
    
    # Backend selection
    backend: str = "pandas"  # "pandas" or "duckdb"
    duckdb_path: str = "telemetry.duckdb"
    
    # Query limits
    max_result_rows: int = 100
    query_timeout_seconds: int = 30


# =============================================================================
# Data Backend Interface
# =============================================================================

class DataBackend:
    """Abstract interface for data backends."""
    
    def load_from_table_storage(self, config: Config) -> int:
        """Load data from Azure Table Storage. Returns row count."""
        raise NotImplementedError
    
    def load_from_jsonl(self, filepath: str) -> int:
        """Load data from JSONL file. Returns row count."""
        raise NotImplementedError
    
    def execute_sql(self, query: str, max_rows: int = 100) -> pd.DataFrame:
        """Execute SQL query and return results as DataFrame."""
        raise NotImplementedError
    
    def get_row_count(self) -> int:
        """Get total row count."""
        raise NotImplementedError
    
    def get_sample_data(self, n: int = 5) -> pd.DataFrame:
        """Get sample rows for context."""
        raise NotImplementedError


class PandasBackend(DataBackend):
    """In-memory pandas backend for smaller datasets."""
    
    def __init__(self):
        self.df: Optional[pd.DataFrame] = None
    
    def load_from_table_storage(self, config: Config) -> int:
        """Load all data from Azure Table Storage into pandas DataFrame."""
        print("Loading data from Azure Table Storage...")
        
        if config.connection_string:
            service = TableServiceClient.from_connection_string(config.connection_string)
        else:
            credential = DefaultAzureCredential()
            endpoint = f"https://{config.storage_account}.table.core.windows.net"
            service = TableServiceClient(endpoint=endpoint, credential=credential)
        
        table_client = service.get_table_client(config.table_name)
        
        # Query all entities
        entities = list(table_client.list_entities())
        
        if not entities:
            raise ValueError(f"No data found in table: {config.table_name}")
        
        self.df = pd.DataFrame(entities)
        print(f"Loaded {len(self.df):,} rows into memory")
        return len(self.df)
    
    def load_from_jsonl(self, filepath: str) -> int:
        """Load data from JSONL file."""
        print(f"Loading data from {filepath}...")
        records = []
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    records.append(json.loads(line))
        
        self.df = pd.DataFrame(records)
        print(f"Loaded {len(self.df):,} rows into memory")
        return len(self.df)
    
    def execute_sql(self, query: str, max_rows: int = 100) -> pd.DataFrame:
        """Execute SQL using pandasql or duckdb on pandas DataFrame."""
        if self.df is None:
            raise ValueError("No data loaded. Call load_from_* first.")
        
        # Use duckdb for SQL execution on pandas (faster than pandasql)
        conn = duckdb.connect()
        conn.register("telemetry_data", self.df)
        
        result = conn.execute(query).fetchdf()
        conn.close()
        
        # Limit results
        return result.head(max_rows)
    
    def get_row_count(self) -> int:
        return len(self.df) if self.df is not None else 0
    
    def get_sample_data(self, n: int = 5) -> pd.DataFrame:
        if self.df is None:
            return pd.DataFrame()
        return self.df.head(n)


class DuckDBBackend(DataBackend):
    """DuckDB backend for larger datasets - stores on disk."""
    
    def __init__(self, db_path: str = "telemetry.duckdb"):
        self.db_path = db_path
        self.conn: Optional[duckdb.DuckDBPyConnection] = None
    
    def _get_connection(self) -> duckdb.DuckDBPyConnection:
        if self.conn is None:
            self.conn = duckdb.connect(self.db_path)
        return self.conn
    
    def load_from_table_storage(self, config: Config) -> int:
        """Load data from Azure Table Storage into DuckDB."""
        print("Loading data from Azure Table Storage into DuckDB...")
        
        if config.connection_string:
            service = TableServiceClient.from_connection_string(config.connection_string)
        else:
            credential = DefaultAzureCredential()
            endpoint = f"https://{config.storage_account}.table.core.windows.net"
            service = TableServiceClient(endpoint=endpoint, credential=credential)
        
        table_client = service.get_table_client(config.table_name)
        
        # Query all entities
        entities = list(table_client.list_entities())
        
        if not entities:
            raise ValueError(f"No data found in table: {config.table_name}")
        
        # Create DuckDB table and insert
        df = pd.DataFrame(entities)
        conn = self._get_connection()
        
        # Drop existing table and create new one
        conn.execute("DROP TABLE IF EXISTS telemetry_data")
        conn.execute("CREATE TABLE telemetry_data AS SELECT * FROM df")
        
        print(f"Loaded {len(df):,} rows into DuckDB")
        return len(df)
    
    def load_from_jsonl(self, filepath: str) -> int:
        """Load data from JSONL file into DuckDB."""
        print(f"Loading data from {filepath} into DuckDB...")
        
        conn = self._get_connection()
        
        # Drop existing table and load directly from JSONL
        conn.execute("DROP TABLE IF EXISTS telemetry_data")
        conn.execute(f"""
            CREATE TABLE telemetry_data AS 
            SELECT * FROM read_json_auto('{filepath}')
        """)
        
        count = conn.execute("SELECT COUNT(*) FROM telemetry_data").fetchone()[0]
        print(f"Loaded {count:,} rows into DuckDB")
        return count
    
    def execute_sql(self, query: str, max_rows: int = 100) -> pd.DataFrame:
        """Execute SQL query on DuckDB."""
        conn = self._get_connection()
        result = conn.execute(query).fetchdf()
        return result.head(max_rows)
    
    def get_row_count(self) -> int:
        conn = self._get_connection()
        try:
            return conn.execute("SELECT COUNT(*) FROM telemetry_data").fetchone()[0]
        except:
            return 0
    
    def get_sample_data(self, n: int = 5) -> pd.DataFrame:
        conn = self._get_connection()
        try:
            return conn.execute(f"SELECT * FROM telemetry_data LIMIT {n}").fetchdf()
        except:
            return pd.DataFrame()
    
    def close(self):
        if self.conn:
            self.conn.close()
            self.conn = None


# =============================================================================
# SQL Generation
# =============================================================================

class SQLGenerator:
    """Generates SQL queries from natural language using LLM."""
    
    def __init__(self, openai_client: AzureOpenAI, model: str):
        self.client = openai_client
        self.model = model
        self.schema_description = TELEMETRY_SCHEMA.get_sql_schema_description()
    
    def generate_sql(self, question: str, sample_data: pd.DataFrame = None) -> str:
        """Generate SQL query from natural language question."""
        
        # Build prompt
        sample_str = ""
        if sample_data is not None and len(sample_data) > 0:
            sample_str = f"\n\nSample data (first 3 rows):\n{sample_data.head(3).to_string()}"
        
        system_prompt = f"""You are a SQL expert. Generate a SQL query to answer the user's question about telemetry data.

{self.schema_description}
{sample_str}

IMPORTANT RULES:
1. Use table name: telemetry_data
2. Use DuckDB SQL syntax (similar to PostgreSQL)
3. For string comparisons, use ILIKE for case-insensitive matching
4. For date filtering, Timestamp is in ISO format string
5. Always include LIMIT clause (max 100) unless aggregating
6. Return ONLY the SQL query, no explanations
7. If the question is ambiguous, make reasonable assumptions

Common query patterns:
- Count: SELECT COUNT(*) FROM telemetry_data WHERE ...
- Filter: SELECT * FROM telemetry_data WHERE Status = 'Critical' LIMIT 100
- Aggregate: SELECT Location, COUNT(*) as count FROM telemetry_data GROUP BY Location
- Top N: SELECT * FROM telemetry_data ORDER BY CPUPercent DESC LIMIT 10
"""

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": question}
            ],
            temperature=0,
            max_tokens=500
        )
        
        sql = response.choices[0].message.content.strip()
        
        # Clean up SQL (remove markdown code blocks if present)
        if sql.startswith("```"):
            lines = sql.split("\n")
            sql = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
        
        return sql.strip()


# =============================================================================
# Result Formatter
# =============================================================================

class ResultFormatter:
    """Formats query results as natural language using LLM."""
    
    def __init__(self, openai_client: AzureOpenAI, model: str):
        self.client = openai_client
        self.model = model
    
    def format_results(
        self,
        question: str,
        sql: str,
        results: pd.DataFrame,
        error: str = None
    ) -> str:
        """Format query results as natural language response."""
        
        if error:
            return f"I encountered an error executing the query: {error}\n\nGenerated SQL: {sql}"
        
        if results.empty:
            return "No results found for your query."
        
        # Convert results to string representation
        if len(results) > 20:
            results_str = results.head(20).to_string()
            results_str += f"\n... and {len(results) - 20} more rows"
        else:
            results_str = results.to_string()
        
        # Use LLM to format response
        system_prompt = """You are a helpful assistant that explains telemetry data query results.
Given the user's question, the SQL query used, and the results, provide a clear and concise answer.

Guidelines:
1. Directly answer the user's question
2. Highlight key findings and patterns
3. If results are aggregated, summarize the statistics
4. Keep response concise but informative
5. Format numbers with proper separators (e.g., 1,234)
6. If there are many results, summarize rather than listing all
"""

        user_content = f"""Question: {question}

SQL Query: {sql}

Results ({len(results)} rows):
{results_str}

Please provide a clear answer to the question based on these results."""

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            temperature=0.3,
            max_tokens=1000
        )
        
        return response.choices[0].message.content.strip()


# =============================================================================
# SQL RAG Agent
# =============================================================================

class SQLRAGAgent:
    """
    Main SQL RAG Agent that orchestrates the entire flow:
    1. Load data from Azure Table Storage
    2. Generate SQL from natural language
    3. Execute SQL query
    4. Format results as natural language
    """
    
    def __init__(self, config: Config = None):
        self.config = config or Config()
        self.backend: Optional[DataBackend] = None
        self.sql_generator: Optional[SQLGenerator] = None
        self.result_formatter: Optional[ResultFormatter] = None
        self.openai_client: Optional[AzureOpenAI] = None
        self._initialized = False
    
    def initialize(self):
        """Initialize the agent with Azure clients and data backend."""
        print("Initializing SQL RAG Agent...")
        
        # Initialize OpenAI client with auto-refreshing token provider
        # This ensures tokens are refreshed automatically and don't expire
        credential = AzureCliCredential()
        token_provider = get_bearer_token_provider(
            credential, "https://cognitiveservices.azure.com/.default"
        )
        
        self.openai_client = AzureOpenAI(
            azure_ad_token_provider=token_provider,
            api_version="2024-02-01",
            azure_endpoint=self.config.openai_endpoint
        )
        
        # Initialize SQL generator and result formatter
        self.sql_generator = SQLGenerator(self.openai_client, self.config.chat_model)
        self.result_formatter = ResultFormatter(self.openai_client, self.config.chat_model)
        
        # Initialize data backend
        if self.config.backend == "duckdb":
            self.backend = DuckDBBackend(self.config.duckdb_path)
        else:
            self.backend = PandasBackend()
        
        self._initialized = True
        print("Agent initialized successfully")
    
    def load_data_from_table(self) -> int:
        """Load data from Azure Table Storage."""
        if not self._initialized:
            self.initialize()
        
        return self.backend.load_from_table_storage(self.config)
    
    def load_data_from_file(self, filepath: str) -> int:
        """Load data from JSONL file (for testing/development)."""
        if not self._initialized:
            self.initialize()
        
        return self.backend.load_from_jsonl(filepath)
    
    def query(self, question: str) -> Dict[str, Any]:
        """
        Process a natural language question and return response.
        
        Returns:
            Dict with keys: question, sql, results, response, error
        """
        if not self._initialized:
            raise RuntimeError("Agent not initialized. Call initialize() first.")
        
        result = {
            "question": question,
            "sql": None,
            "results": None,
            "response": None,
            "error": None,
            "row_count": 0
        }
        
        try:
            # Step 1: Generate SQL from question
            sample_data = self.backend.get_sample_data(3)
            sql = self.sql_generator.generate_sql(question, sample_data)
            result["sql"] = sql
            
            # Step 2: Execute SQL
            df_results = self.backend.execute_sql(sql, self.config.max_result_rows)
            result["results"] = df_results.to_dict(orient="records")
            result["row_count"] = len(df_results)
            
            # Step 3: Format results
            response = self.result_formatter.format_results(
                question, sql, df_results
            )
            result["response"] = response
            
        except Exception as e:
            result["error"] = str(e)
            result["response"] = f"Error processing query: {str(e)}"
        
        return result
    
    def get_schema(self) -> str:
        """Get the data schema description."""
        return TELEMETRY_SCHEMA.get_sql_schema_description()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about loaded data."""
        return {
            "backend": self.config.backend,
            "row_count": self.backend.get_row_count() if self.backend else 0,
            "initialized": self._initialized
        }
    
    def close(self):
        """Clean up resources."""
        if self.backend and hasattr(self.backend, 'close'):
            self.backend.close()


# =============================================================================
# Agent Framework Integration (Tools)
# =============================================================================

# Global agent instance for tool functions
_agent: Optional[SQLRAGAgent] = None


def get_agent() -> SQLRAGAgent:
    """Get or create the global agent instance."""
    global _agent
    if _agent is None:
        _agent = SQLRAGAgent()
    return _agent


def set_agent(agent: SQLRAGAgent):
    """Set the global agent instance."""
    global _agent
    _agent = agent


# Tool function definitions for Microsoft Agent Framework
try:
    from agent_framework import tool
    
    @tool(approval_mode="never_require")
    def query_telemetry(
        question: Annotated[str, "Natural language question about the telemetry data"]
    ) -> str:
        """
        Query telemetry data using natural language.
        Converts the question to SQL, executes it, and returns a formatted response.
        Use this for any questions about device status, performance metrics, events, etc.
        """
        agent = get_agent()
        result = agent.query(question)
        return result["response"]
    
    @tool(approval_mode="never_require")
    def get_telemetry_schema() -> str:
        """
        Get the schema of the telemetry data table.
        Returns column names, types, and descriptions.
        Use this to understand what data is available for querying.
        """
        return TELEMETRY_SCHEMA.get_sql_schema_description()
    
    @tool(approval_mode="never_require")
    def execute_sql_query(
        sql: Annotated[str, "SQL query to execute on the telemetry_data table"]
    ) -> str:
        """
        Execute a raw SQL query on the telemetry data.
        Returns results as JSON. Use for complex queries or when you need specific data.
        """
        agent = get_agent()
        try:
            results = agent.backend.execute_sql(sql, 50)
            return json.dumps(results.to_dict(orient="records"), indent=2)
        except Exception as e:
            return f"Error executing SQL: {str(e)}"

except ImportError:
    # Agent framework not available, tools will be registered differently
    pass
