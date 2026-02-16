# SQL RAG Agent for Network Telemetry Data

A Text-to-SQL RAG (Retrieval Augmented Generation) solution for querying network connectivity telemetry data using natural language. Built with Azure OpenAI and designed to help IT teams analyze Wi-Fi, DNS, and Zscaler connectivity issues.

## Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   User Query    │────▶│  Azure OpenAI   │────▶│   SQL Query     │
│ "Show devices   │     │   (GPT-4.1)     │     │ SELECT * FROM   │
│  with poor WiFi"│     │ Text-to-SQL     │     │ telemetry_data  │
└─────────────────┘     └─────────────────┘     │ WHERE RSSI<-70  │
                                                └────────┬────────┘
                                                         │
┌─────────────────┐     ┌─────────────────┐             │
│   Natural       │◀────│  Azure OpenAI   │◀────────────┘
│   Language      │     │   Result        │     ┌─────────────────┐
│   Response      │     │   Formatting    │◀────│   DataFrame     │
└─────────────────┘     └─────────────────┘     │   Query Result  │
                                                └─────────────────┘
```

## Data Flow

1. **Startup**: Server loads all data from Azure Table Storage (one-time, ~90 seconds for 200k records)
2. **In-Memory**: Data stored as pandas DataFrame for fast query execution
3. **Query**: LLM converts natural language → SQL → Execute against DataFrame → Format response
4. **Persistence**: Data stays in memory until server stops (no repeated Azure calls)

## Azure Resources Required

| Resource | Description |
|----------|-------------|
| Azure Storage Account | For storing telemetry data in Table Storage |
| Azure Table | Table within the storage account (default: TelemetrySQLRAG) |
| Azure OpenAI | For GPT-4.1 model deployment |

### Environment Variables

Set these before running:
```bash
export STORAGE_ACCOUNT="your-storage-account-name"
export TABLE_NAME="TelemetrySQLRAG"
export OPENAI_ENDPOINT="https://your-aoai-resource.openai.azure.com/"
export CHAT_MODEL="gpt-4.1"
```

## Components

| File | Description |
|------|-------------|
| `schema.py` | Data schema definition with enums and column descriptions |
| `generate_data.py` | Generate 100k+ synthetic telemetry records |
| `upload_to_table.py` | Bulk upload to Azure Table Storage |
| `sql_rag_agent.py` | Core SQL RAG agent implementation |
| `console_app.py` | Interactive console application |
| `api_server.py` | Flask REST API backend |
| `templates/index.html` | Web UI for the chat interface |

## Quick Start

### Prerequisites

- Python 3.10+
- Azure CLI logged in (`az login`)
- Azure OpenAI resource with GPT-4 deployment
- Azure Storage Account with Table Storage enabled

### 1. Install Dependencies

```bash
cd sql-rag-agent
pip install -r requirements.txt
```

### 2. Generate Test Data (Optional)

```bash
# Generate 100,000 records (takes ~3 seconds with parallel processing)
python generate_data.py -n 100000 -o telemetry_100k.jsonl

# Or fewer records for testing
python generate_data.py -n 10000 -o telemetry_10k.jsonl
```

### 3. Upload to Azure Table Storage (Optional)

```bash
# Using Azure CLI authentication
az login
python upload_to_table.py -i telemetry_100k.jsonl -t TelemetrySQLRAG
```

### 4. Run Console Application

```bash
# Using Azure Table Storage (default - loads at startup)
python console_app.py

# Using local JSONL file (faster startup for development)
python console_app.py -f telemetry_100k.jsonl

# Using DuckDB backend (better for larger datasets)
python console_app.py --backend duckdb
```

### 5. Run Web UI

```bash
# Start Flask server (loads from Azure Table Storage by default)
python api_server.py --port 5000

# Or use local file for faster development
$env:USE_LOCAL_FILE="true"
python api_server.py --port 5000

# Open in browser: http://localhost:5000
```

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `STORAGE_ACCOUNT` | (required) | Azure Storage account name |
| `TABLE_NAME` | TelemetrySQLRAG | Azure Table name |
| `STORAGE_CONNECTION_STRING` | (none) | Connection string (if not using identity) |
| `OPENAI_ENDPOINT` | (required) | Azure OpenAI endpoint URL |
| `CHAT_MODEL` | gpt-4.1 | Model deployment name |
| `DATA_BACKEND` | pandas | Backend engine: `pandas` or `duckdb` |
| `DATA_FILE` | telemetry_100k.jsonl | Local data file path |
| `USE_LOCAL_FILE` | false | Set to `true` to load from local file instead of Azure |

### Backend Selection

| Backend | Best For | Memory Usage | Speed |
|---------|----------|--------------|-------|
| `pandas` | < 500k rows | High (in-memory) | Fast queries |
| `duckdb` | 500k - 10M+ rows | Low (on-disk) | Very fast queries |

## Data Schema

The network telemetry schema includes:

**Device Information:**
- `DeviceId`, `DeviceName`, `UserName`, `OperatingSystem`, `OSBuild`
- `City`, `Office`, `Building`, `Latitude`, `Longitude`

**Wi-Fi Connectivity:**
- `SSID` - Wi-Fi network name (Corp-5G, Guest-Network, Home-WiFi, etc.)
- `BSSID` - Access point MAC address
- `RSSI` - Signal strength in dBm (< -70 = poor)
- `WiFiFrequency` - 2.4 GHz or 5 GHz
- `WiFiChannel` - Channel number
- `NetworkType` - Office Wireless, Office Wired, Home WiFi, etc.
- `StickyAP` - Sticky AP status (0=Normal, 1=Sticky, 2=Very Sticky, 3=Roaming Disabled)
- `RoamingAggressiveness` - Lowest, Low, Medium, High, Highest

**DNS & Network Performance:**
- `DNSLatencyMs` - DNS resolution latency in milliseconds
- `DNSFail` - Count of DNS failures
- `WebSpeedMbps` - Web speed test result
- `PacketLossPercent` - Packet loss percentage
- `InboundErrors`, `OutboundErrors` - Network error counts

**Zscaler / ZIA Status:**
- `ZIAState` - Active, Inactive, Error, Connecting
- `ZIACity` - Zscaler edge city

**Data Center Connectivity:**
- `ConnectedDC` - Current connected data center
- `PreferredDC` - Preferred data center (mismatch indicates issues)

**Device Health:**
- `OverallStatus` - Healthy, PoorSignal, DNSIssue, ConnectionLost, ZscalerIssue
- `HealthTrend` - Healthy, Degraded, Improving, Unhealthy
- `Recommendations` - Suggested actions (Upgrade Wi-Fi driver, Restart Zscaler, etc.)

**Driver Information:**
- `WiFiDriverName`, `WiFiDriverVersion`, `WiFiDriverDate`
- `DriverOutdated` - 1 if driver needs update
- `CPVersion`, `LatestCPVersion` - Connectivity probe versions

## Example Queries

```
# Natural Language Questions - Wi-Fi
- Which devices have poor Wi-Fi signal strength (RSSI < -70)?
- How many devices are using 2.4 GHz vs 5 GHz Wi-Fi?
- Which SSID has the most connected devices?
- Show devices connected to Sticky APs (StickyAP = 1 or 3)
- Which adapters have RoamingAggressiveness = Lowest?

# DNS & Performance
- Which SSID has the most DNS failures?
- Show devices with high DNS latency (> 200 ms)
- List devices with low web speed (< 5 Mbps) despite good RSSI
- Which devices have frequent inbound/outbound errors?

# Zscaler
- Which devices have ZIAState = Inactive?
- Show devices connected to Zscaler but with DNS failures
- How many devices have ZIACity mismatch?

# Data Center
- Show devices where ConnectedDC ≠ PreferredDC
- Which data centers have the most connected devices?

# Device Health
- Which devices have OverallStatus = PoorSignal or DNSIssue?
- Show devices with HealthTrend = Unhealthy
- Which devices have outdated driver versions?
- Average web speed per office

# Location-based
- Which offices have the highest number of connected devices?
- Top 5 cities with most connectivity issues
- Show devices in London with poor signal

# Direct SQL (in console)
sql SELECT SSID, COUNT(*) as count FROM telemetry_data GROUP BY SSID ORDER BY count DESC
sql SELECT City, AVG(RSSI) as avg_rssi FROM telemetry_data WHERE RSSI IS NOT NULL GROUP BY City
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/schema` | Get data schema |
| GET | `/api/stats` | Get data statistics |
| POST | `/api/query` | Natural language query |
| POST | `/api/sql` | Execute raw SQL |
| GET | `/api/sample` | Get sample data |
| GET | `/api/suggestions` | Get suggested questions |

### Example API Call

```bash
# Natural language query
curl -X POST http://localhost:5000/api/query \
  -H "Content-Type: application/json" \
  -d '{"question": "Which devices have poor Wi-Fi signal?"}'

# Response:
{
  "question": "Which devices have poor Wi-Fi signal?",
  "sql": "SELECT DeviceName, City, SSID, RSSI FROM telemetry_data WHERE RSSI < -70 LIMIT 100;",
  "response": "Found 15,234 devices with poor Wi-Fi signal (RSSI < -70 dBm)...",
  "row_count": 100,
  "results": [...]
}

# Direct SQL query
curl -X POST http://localhost:5000/api/sql \
  -H "Content-Type: application/json" \
  -d '{"sql": "SELECT SSID, COUNT(*) as count FROM telemetry_data GROUP BY SSID ORDER BY count DESC"}'
```

## Scaling Recommendations

### For Different Data Sizes

| Data Size | Recommendation |
|-----------|----------------|
| < 100k rows | In-memory pandas, single instance |
| 100k - 500k rows | In-memory pandas with adequate RAM |
| 500k - 5M rows | DuckDB backend, parquet files |
| 5M - 50M rows | Azure SQL Database, pagination |
| > 50M rows | Azure Synapse Analytics |

### Production Architecture

For production workloads with huge datasets:

1. **Store data in Azure SQL / Synapse** instead of loading into memory
2. **LLM generates SQL** → Execute against Azure SQL → Return results
3. **Add query caching** for frequently asked questions
4. **Implement pagination** for large result sets
5. **Use Azure Functions** for serverless scaling

```
┌─────────────┐     ┌─────────────┐     ┌─────────────────────┐
│   Web UI    │────▶│  Flask API  │────▶│   Azure SQL / Synapse│
│ or Console  │     │  (Stateless)│     │   (Data stored here) │
└─────────────┘     └─────────────┘     └─────────────────────┘
                           │
                           ▼
                    ┌─────────────┐
                    │ Azure OpenAI│
                    │ (GPT-4)     │
                    └─────────────┘
```

## Troubleshooting

### Common Issues

1. **"Access token is missing, invalid, or expired" (401 Error)**
   - Ensure Azure CLI is logged in: `az login`
   - Token may have expired - restart the server to refresh credentials
   - Check you have access to Azure OpenAI resource

2. **"Failed to process query" in Web UI**
   - Check browser console for errors (F12)
   - May be NaN values in data - server sanitizes these automatically
   - Check server logs for details

3. **Slow startup (~90 seconds)**
   - Normal when loading from Azure Table Storage (200k records)
   - Use `$env:USE_LOCAL_FILE="true"` for faster development

4. **"No data loaded"**
   - Generate data first: `python generate_data.py`
   - Or check Azure Table has data: `az storage entity list --table-name TelemetrySQLRAG`

5. **SQL Errors**
   - Check the generated SQL syntax
   - Column names are case-sensitive
   - Use DuckDB SQL syntax (similar to PostgreSQL)

6. **Memory Issues with Large Data**
   - Switch to DuckDB backend: `--backend duckdb`
   - Or use Azure SQL for production workloads

7. **Storage account access denied**
   - Enable public network access: `az storage account update --name YOUR_STORAGE_ACCOUNT --public-network-access Enabled`
   - Or configure private endpoints

## License

MIT License - Feel free to use and modify for your projects.
