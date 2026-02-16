"""
SQL RAG Flask API Backend
==========================
REST API for the SQL RAG Agent.
Provides endpoints for querying telemetry data using natural language.

Endpoints:
    GET  /api/health       - Health check
    GET  /api/schema       - Get data schema
    GET  /api/stats        - Get data statistics
    POST /api/query        - Natural language query
    POST /api/sql          - Execute raw SQL
    GET  /api/sample       - Get sample data
"""

import os
import json
import logging
import math
from pathlib import Path
from typing import Optional

from flask import Flask, request, jsonify, render_template
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS

from sql_rag_agent import SQLRAGAgent, Config


# =============================================================================
# Custom JSON Provider to handle NaN values
# =============================================================================

class NaNSafeJSONProvider(DefaultJSONProvider):
    """JSON provider that converts NaN/Infinity to null for valid JSON."""
    
    def dumps(self, obj, **kwargs):
        return json.dumps(obj, default=self.default, ensure_ascii=False, 
                         allow_nan=False, **kwargs)
    
    def default(self, obj):
        if isinstance(obj, float):
            if math.isnan(obj) or math.isinf(obj):
                return None
        return super().default(obj)


def sanitize_for_json(obj):
    """Recursively sanitize data to be JSON-safe (convert NaN/Inf to None)."""
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_for_json(item) for item in obj]
    elif isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    return obj

# =============================================================================
# Configuration
# =============================================================================

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Flask app
app = Flask(__name__, 
            static_folder='static',
            template_folder='templates')
CORS(app)

# Global agent instance
agent: Optional[SQLRAGAgent] = None


# =============================================================================
# Initialization
# =============================================================================

def initialize_agent():
    """Initialize the SQL RAG agent."""
    global agent
    
    if agent is not None:
        return
    
    logger.info("Initializing SQL RAG Agent...")
    
    # Configuration from environment variables or defaults
    # Set these environment variables before running:
    # - STORAGE_ACCOUNT: Azure Storage account name
    # - TABLE_NAME: Azure Table name
    # - OPENAI_ENDPOINT: Azure OpenAI endpoint URL
    # - CHAT_MODEL: Model deployment name
    config = Config(
        storage_account=os.getenv("STORAGE_ACCOUNT", "your-storage-account"),
        table_name=os.getenv("TABLE_NAME", "TelemetrySQLRAG"),
        connection_string=os.getenv("STORAGE_CONNECTION_STRING"),
        backend=os.getenv("DATA_BACKEND", "pandas"),
        openai_endpoint=os.getenv("OPENAI_ENDPOINT", "https://your-aoai-resource.openai.azure.com/"),
        chat_model=os.getenv("CHAT_MODEL", "gpt-4.1")
    )
    
    agent = SQLRAGAgent(config)
    agent.initialize()
    
    # Load data - Azure Table Storage by default (one-time load at startup)
    # Data stays in memory until server is stopped
    use_local_file = os.getenv("USE_LOCAL_FILE", "false").lower() == "true"
    data_file = os.getenv("DATA_FILE", "telemetry_100k.jsonl")
    
    if use_local_file and Path(data_file).exists():
        logger.info(f"Loading data from local file: {data_file}")
        row_count = agent.load_data_from_file(data_file)
    else:
        logger.info("Loading data from Azure Table Storage (one-time load)...")
        row_count = agent.load_data_from_table()
    
    logger.info(f"Agent initialized with {row_count:,} records")
    logger.info("Data loaded into memory - will persist until server stops")


# =============================================================================
# API Routes
# =============================================================================

@app.route("/")
def index():
    """Serve the main UI page."""
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def health_check():
    """Health check endpoint."""
    global agent
    return jsonify({
        "status": "healthy",
        "agent_initialized": agent is not None,
        "row_count": agent.get_stats()["row_count"] if agent else 0
    })


@app.route("/api/schema", methods=["GET"])
def get_schema():
    """Get the data schema."""
    global agent
    if agent is None:
        return jsonify({"error": "Agent not initialized"}), 503
    
    return jsonify({
        "schema": agent.get_schema(),
        "columns": list(agent.backend.get_sample_data(1).columns) if agent.backend else []
    })


@app.route("/api/stats", methods=["GET"])
def get_stats():
    """Get data statistics."""
    global agent
    if agent is None:
        return jsonify({"error": "Agent not initialized"}), 503
    
    return jsonify(agent.get_stats())


@app.route("/api/query", methods=["POST"])
def query():
    """
    Execute a natural language query.
    
    Request body:
        {"question": "How many devices are critical?"}
    
    Response:
        {
            "question": "...",
            "sql": "...",
            "response": "...",
            "row_count": 10,
            "results": [...],
            "error": null
        }
    """
    global agent
    if agent is None:
        return jsonify({"error": "Agent not initialized"}), 503
    
    data = request.get_json()
    
    if not data or "question" not in data:
        return jsonify({"error": "Missing 'question' field"}), 400
    
    question = data["question"].strip()
    
    if not question:
        return jsonify({"error": "Empty question"}), 400
    
    logger.info(f"Query: {question}")
    
    try:
        result = agent.query(question)
        
        # Sanitize NaN values for valid JSON
        result = sanitize_for_json(result)
        
        # Limit results sent to UI to prevent large payloads
        # Keep only first 10 rows for display, but keep full response
        if result.get("results") and len(result["results"]) > 10:
            result["results_truncated"] = True
            result["results_total"] = len(result["results"])
            result["results"] = result["results"][:10]
        
        return jsonify(result)
    except Exception as e:
        logger.error(f"Query error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/sql", methods=["POST"])
def execute_sql():
    """
    Execute a raw SQL query.
    
    Request body:
        {"sql": "SELECT COUNT(*) FROM telemetry_data"}
    
    Response:
        {
            "sql": "...",
            "results": [...],
            "row_count": 1,
            "error": null
        }
    """
    global agent
    if agent is None:
        return jsonify({"error": "Agent not initialized"}), 503
    
    data = request.get_json()
    
    if not data or "sql" not in data:
        return jsonify({"error": "Missing 'sql' field"}), 400
    
    sql = data["sql"].strip()
    max_rows = data.get("max_rows", 100)
    
    logger.info(f"SQL: {sql}")
    
    try:
        results = agent.backend.execute_sql(sql, max_rows)
        result_dict = sanitize_for_json(results.to_dict(orient="records"))
        return jsonify({
            "sql": sql,
            "results": result_dict,
            "row_count": len(results),
            "error": None
        })
    except Exception as e:
        logger.error(f"SQL error: {e}")
        return jsonify({
            "sql": sql,
            "results": [],
            "row_count": 0,
            "error": str(e)
        }), 400


@app.route("/api/sample", methods=["GET"])
def get_sample():
    """Get sample data rows."""
    global agent
    if agent is None:
        return jsonify({"error": "Agent not initialized"}), 503
    
    n = request.args.get("n", 10, type=int)
    n = min(n, 100)  # Limit to 100 rows
    
    sample = agent.backend.get_sample_data(n)
    
    return jsonify({
        "rows": sanitize_for_json(sample.to_dict(orient="records")),
        "count": len(sample)
    })


@app.route("/api/suggestions", methods=["GET"])
def get_suggestions():
    """Get suggested questions for the UI."""
    suggestions = [
        "How many devices are connected to the same BSSID?",
        "Which SSID has the most DNS failures?",
        "Which devices have poor Wi-Fi signal strength (RSSI < -70 dBm)?",
        "Show devices with high DNS latency (> 200 ms)",
        "Which devices have frequent inbound/outbound errors?",
        "List devices with low web speed (< 5 Mbps) despite good RSSI",
        "Which devices are connected to Sticky APs (StickyAP = 1 or 3)?",
        "How many devices are using 2.4 GHz vs 5 GHz Wi-Fi frequency?",
        "Which adapters have RoamingAggressiveness = Lowest?",
        "Show devices connected to Zscaler but with DNS failures",
        "Which offices have the highest number of connected devices?",
        "Which devices have ZIAState = Inactive?",
        "How many devices have ZIACity mismatch?",
        "Show devices where ConnectedDC ≠ PreferredDC",
        "Which devices have OverallStatus = PoorSignal or DNSIssue?",
        "Show devices with HealthTrend = Unhealthy",
        "Which devices have outdated driver versions?",
        "Which devices have CPVersion mismatch compared to the latest?",
        "Average web speed per office",
        "Show devices with NetworkType = Office Wireless and poor RSSI",
        "Which devices have Latitude or Longitude = 0 (invalid location)?",
        "Which devices have ZIAState = Active but DNSFail = 1?",
        "Which devices have Recommendations containing 'Upgrade Wi-Fi driver'?",
        "Identify top 5 cities and buildings with most connectivity issues",
        "When was the last reboot date of device Test101?"
    ]
    return jsonify({"suggestions": suggestions})


# =============================================================================
# Error Handlers
# =============================================================================

@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": "Internal server error"}), 500


# =============================================================================
# Main
# =============================================================================

def create_app():
    """Factory function for creating the Flask app."""
    initialize_agent()
    return app


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="SQL RAG Flask API Server")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind to")
    parser.add_argument("--port", type=int, default=5000, help="Port to bind to")
    parser.add_argument("--debug", action="store_true", help="Enable debug mode")
    parser.add_argument("--data-file", type=str, help="Path to data JSONL file")
    
    args = parser.parse_args()
    
    # Set environment variable if data file specified
    if args.data_file:
        os.environ["DATA_FILE"] = args.data_file
    
    # Initialize agent
    initialize_agent()
    
    # Run server
    print(f"\n🚀 Starting SQL RAG API Server at http://{args.host}:{args.port}")
    print("   API docs: /api/health, /api/query, /api/schema, /api/stats")
    print("   UI: http://localhost:5000/\n")
    
    app.run(host=args.host, port=args.port, debug=args.debug)
