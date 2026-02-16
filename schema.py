"""
Network Connectivity & Wi-Fi Telemetry Schema
==============================================
Schema for network connectivity monitoring with Zscaler integration.
Supports queries about Wi-Fi signal, DNS issues, Zscaler state, and device health.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any
from enum import Enum
import json

# =============================================================================
# Enumerations for constrained fields
# =============================================================================

class OverallStatus(str, Enum):
    HEALTHY = "Healthy"
    POOR_SIGNAL = "PoorSignal"
    DNS_ISSUE = "DNSIssue"
    CONNECTIVITY_ISSUE = "ConnectivityIssue"
    ZIA_ISSUE = "ZIAIssue"
    LATENCY_ISSUE = "LatencyIssue"


class HealthTrend(str, Enum):
    HEALTHY = "Healthy"
    UNHEALTHY = "Unhealthy"
    DEGRADING = "Degrading"
    IMPROVING = "Improving"
    STABLE = "Stable"


class ZIAState(str, Enum):
    ACTIVE = "Active"
    INACTIVE = "Inactive"
    TUNNEL_DOWN = "TunnelDown"
    AUTHENTICATING = "Authenticating"
    DISABLED = "Disabled"


class NetworkType(str, Enum):
    OFFICE_WIRELESS = "Office Wireless"
    OFFICE_WIRED = "Office Wired"
    HOME_WIRELESS = "Home Wireless"
    HOME_WIRED = "Home Wired"
    MOBILE_HOTSPOT = "Mobile Hotspot"
    VPN = "VPN"
    UNKNOWN = "Unknown"


class WiFiFrequency(str, Enum):
    GHZ_2_4 = "2.4 GHz"
    GHZ_5 = "5 GHz"
    GHZ_6 = "6 GHz"


class RoamingAggressiveness(str, Enum):
    LOWEST = "Lowest"
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    HIGHEST = "Highest"


class OperatingSystem(str, Enum):
    WIN_11_23H2 = "Windows 11 23H2"
    WIN_11_22H2 = "Windows 11 22H2"
    WIN_10_22H2 = "Windows 10 22H2"
    WIN_10_21H2 = "Windows 10 21H2"
    MACOS_SONOMA = "macOS Sonoma"
    MACOS_VENTURA = "macOS Ventura"


# =============================================================================
# Location Data
# =============================================================================

CITIES = [
    "New York", "Los Angeles", "Chicago", "Houston", "Phoenix",
    "San Francisco", "Seattle", "Denver", "Boston", "Atlanta",
    "Mumbai", "Bangalore", "Hyderabad", "Chennai", "Pune",
    "London", "Manchester", "Dublin", "Paris", "Berlin",
    "Singapore", "Tokyo", "Sydney", "Toronto", "Vancouver"
]

BUILDINGS = [
    "HQ Tower", "Tech Park A", "Tech Park B", "Innovation Center",
    "Campus Building 1", "Campus Building 2", "Campus Building 3",
    "Downtown Office", "Midtown Office", "Suburban Office",
    "East Wing", "West Wing", "North Tower", "South Tower",
    "Building Alpha", "Building Beta", "Building Gamma"
]

OFFICES = [
    "NYC-HQ", "NYC-Downtown", "LA-Main", "LA-Tech", "CHI-Loop",
    "SF-Financial", "SF-Mission", "SEA-Redmond", "DEN-Tech", "BOS-Cambridge",
    "ATL-Midtown", "MUM-BKC", "BLR-Whitefield", "HYD-Hitech", "CHN-OMR",
    "LON-Canary", "MAN-Central", "DUB-IFSC", "PAR-Defense", "BER-Mitte",
    "SIN-CBD", "TYO-Shibuya", "SYD-CBD", "TOR-Downtown", "VAN-Waterfront"
]

ZSCALER_DCS = [
    "NYC-DC1", "NYC-DC2", "LA-DC1", "CHI-DC1", "SF-DC1",
    "LON-DC1", "LON-DC2", "FRA-DC1", "SIN-DC1", "SYD-DC1",
    "MUM-DC1", "BLR-DC1", "TYO-DC1", "TOR-DC1"
]

SSIDS = [
    "CORP-WiFi", "CORP-WiFi-5G", "CORP-Guest", "CORP-Secure",
    "Office-Main", "Office-5GHz", "Conference-WiFi",
    "Home-Network", "Home-5G", "Guest-Network"
]

WIFI_DRIVERS = [
    ("Intel Wi-Fi 6E AX211", "22.240.0.4", "2024-01-15"),
    ("Intel Wi-Fi 6E AX211", "22.220.0.5", "2023-09-20"),
    ("Intel Wi-Fi 6E AX211", "22.200.0.3", "2023-06-10"),  # Outdated
    ("Intel Wi-Fi 6 AX201", "22.180.0.2", "2023-03-05"),
    ("Intel Wi-Fi 6 AX201", "22.100.0.1", "2022-08-15"),  # Outdated
    ("Realtek RTL8852BE", "6001.10.350.2", "2024-02-01"),
    ("Realtek RTL8852BE", "6001.10.330.1", "2023-07-20"),  # Outdated
    ("Qualcomm FastConnect 6900", "1.0.0.1456", "2024-01-20"),
    ("Qualcomm FastConnect 6900", "1.0.0.1200", "2023-04-10"),  # Outdated
    ("Broadcom BCM43684", "7.35.143.125", "2023-11-30"),
]

CP_VERSIONS = ["3.5.0", "3.4.2", "3.4.1", "3.4.0", "3.3.5", "3.3.0"]
LATEST_CP_VERSION = "3.5.0"

OS_BUILDS = {
    "Windows 11 23H2": ["22631.3007", "22631.2861", "22631.2715"],
    "Windows 11 22H2": ["22621.3007", "22621.2861", "22621.2715"],
    "Windows 10 22H2": ["19045.3803", "19045.3693", "19045.3570"],
    "Windows 10 21H2": ["19044.3803", "19044.3693", "19044.3570"],
    "macOS Sonoma": ["14.3", "14.2.1", "14.2"],
    "macOS Ventura": ["13.6.4", "13.6.3", "13.6.2"],
}

RECOMMENDATIONS = [
    "Upgrade Wi-Fi driver",
    "Check DNS settings",
    "Move closer to access point",
    "Switch to 5 GHz network",
    "Restart Zscaler client",
    "Check network cable connection",
    "Update Zscaler to latest version",
    "Contact IT Support for AP replacement",
    "Disable VPN for troubleshooting",
    "Reset network adapter",
    None, None, None, None, None  # Many devices have no recommendations
]


# =============================================================================
# Schema Definition
# =============================================================================

@dataclass
class NetworkTelemetrySchema:
    """
    Complete schema for network connectivity telemetry data.
    Optimized for Wi-Fi, DNS, and Zscaler monitoring queries.
    """
    
    columns: Dict[str, Dict[str, Any]] = field(default_factory=lambda: {
        # Primary identifiers
        "PartitionKey": {
            "type": "string",
            "description": "Partition key (City)",
            "nullable": False
        },
        "RowKey": {
            "type": "string",
            "description": "Unique row identifier (UUID)",
            "nullable": False
        },
        
        # Device identification
        "DeviceName": {
            "type": "string",
            "description": "Device hostname (e.g., YOURCOMPANY-PC-001, Test101)",
            "nullable": False
        },
        "DeviceId": {
            "type": "string",
            "description": "Unique device identifier",
            "nullable": False
        },
        "UserName": {
            "type": "string",
            "description": "Logged in user (e.g., john.doe@company.com)",
            "nullable": True
        },
        "OperatingSystem": {
            "type": "string",
            "description": "OS name and version",
            "nullable": False,
            "values": [e.value for e in OperatingSystem]
        },
        "OSBuild": {
            "type": "string",
            "description": "OS build number (e.g., 22631.3007, 19045.3803)",
            "nullable": False
        },
        
        # Location
        "City": {
            "type": "string",
            "description": "City where device is located",
            "nullable": False,
            "values": CITIES
        },
        "Building": {
            "type": "string",
            "description": "Building name",
            "nullable": True,
            "values": BUILDINGS
        },
        "Office": {
            "type": "string",
            "description": "Office location code",
            "nullable": False,
            "values": OFFICES
        },
        "Latitude": {
            "type": "float",
            "description": "GPS latitude (0 indicates invalid/missing)",
            "nullable": False,
            "range": [-90.0, 90.0]
        },
        "Longitude": {
            "type": "float",
            "description": "GPS longitude (0 indicates invalid/missing)",
            "nullable": False,
            "range": [-180.0, 180.0]
        },
        
        # Wi-Fi / Network Connection
        "NetworkType": {
            "type": "string",
            "description": "Type of network connection",
            "nullable": False,
            "values": [e.value for e in NetworkType]
        },
        "SSID": {
            "type": "string",
            "description": "Wi-Fi network name (SSID)",
            "nullable": True
        },
        "BSSID": {
            "type": "string",
            "description": "Access point MAC address (BSSID)",
            "nullable": True
        },
        "RSSI": {
            "type": "integer",
            "description": "Wi-Fi signal strength in dBm (typical: -30 to -90, lower/more negative is weaker). Poor signal < -70 dBm",
            "nullable": True,
            "range": [-100, 0]
        },
        "WiFiFrequency": {
            "type": "string",
            "description": "Wi-Fi frequency band",
            "nullable": True,
            "values": [e.value for e in WiFiFrequency]
        },
        "WiFiChannel": {
            "type": "integer",
            "description": "Wi-Fi channel number",
            "nullable": True,
            "range": [1, 165]
        },
        "StickyAP": {
            "type": "integer",
            "description": "Sticky AP indicator (0=No, 1=Yes-Mild, 3=Yes-Severe)",
            "nullable": False,
            "values": [0, 1, 3]
        },
        "RoamingAggressiveness": {
            "type": "string",
            "description": "Wi-Fi adapter roaming aggressiveness setting",
            "nullable": True,
            "values": [e.value for e in RoamingAggressiveness]
        },
        
        # Network Performance
        "WebSpeedMbps": {
            "type": "float",
            "description": "Web speed test result in Mbps. Poor speed < 5 Mbps",
            "nullable": False,
            "range": [0.0, 1000.0]
        },
        "DNSLatencyMs": {
            "type": "float",
            "description": "DNS resolution latency in milliseconds. High latency > 200 ms",
            "nullable": False,
            "range": [0.0, 5000.0]
        },
        "DNSFail": {
            "type": "integer",
            "description": "DNS failure flag (0=Success, 1=Failed)",
            "nullable": False,
            "values": [0, 1]
        },
        "InboundErrors": {
            "type": "integer",
            "description": "Count of inbound network errors",
            "nullable": False,
            "range": [0, 100000]
        },
        "OutboundErrors": {
            "type": "integer",
            "description": "Count of outbound network errors",
            "nullable": False,
            "range": [0, 100000]
        },
        "PacketLossPercent": {
            "type": "float",
            "description": "Packet loss percentage",
            "nullable": False,
            "range": [0.0, 100.0]
        },
        
        # Zscaler / ZIA
        "ZIAState": {
            "type": "string",
            "description": "Zscaler Internet Access state",
            "nullable": False,
            "values": [e.value for e in ZIAState]
        },
        "ZIACity": {
            "type": "string",
            "description": "ZIA connected city (empty or mismatched = potential issue)",
            "nullable": True
        },
        "ConnectedDC": {
            "type": "string",
            "description": "Currently connected Zscaler data center",
            "nullable": True
        },
        "PreferredDC": {
            "type": "string",
            "description": "Preferred Zscaler data center based on location",
            "nullable": True
        },
        
        # Device Health
        "OverallStatus": {
            "type": "string",
            "description": "Overall device connectivity status",
            "nullable": False,
            "values": [e.value for e in OverallStatus]
        },
        "HealthTrend": {
            "type": "string",
            "description": "Health trend over time",
            "nullable": False,
            "values": [e.value for e in HealthTrend]
        },
        
        # Driver Information
        "WiFiDriverName": {
            "type": "string",
            "description": "Wi-Fi adapter/driver name",
            "nullable": True
        },
        "WiFiDriverVersion": {
            "type": "string",
            "description": "Wi-Fi adapter driver version",
            "nullable": True
        },
        "WiFiDriverDate": {
            "type": "string",
            "description": "Wi-Fi driver date (YYYY-MM-DD)",
            "nullable": True
        },
        "DriverOutdated": {
            "type": "integer",
            "description": "Flag indicating outdated driver (0=Current, 1=Outdated)",
            "nullable": False,
            "values": [0, 1]
        },
        "CPVersion": {
            "type": "string",
            "description": "Connectivity probe/agent version",
            "nullable": True
        },
        "LatestCPVersion": {
            "type": "string",
            "description": "Latest available CP version for comparison",
            "nullable": True
        },
        
        # Timestamps
        "Timestamp": {
            "type": "datetime",
            "description": "Telemetry collection timestamp",
            "nullable": False
        },
        "LastRebootDate": {
            "type": "datetime",
            "description": "Last device reboot timestamp",
            "nullable": True
        },
        "LastConnectedDate": {
            "type": "datetime",
            "description": "Last successful connection timestamp",
            "nullable": True
        },
        
        # Recommendations
        "Recommendations": {
            "type": "string",
            "description": "Auto-generated recommendations (e.g., 'Upgrade Wi-Fi driver', 'Check DNS settings')",
            "nullable": True
        }
    })
    
    def get_sql_schema_description(self) -> str:
        """Generate a human-readable schema description for LLM prompts."""
        lines = ["Table: telemetry_data", "Columns:"]
        for col_name, col_info in self.columns.items():
            col_type = col_info["type"]
            desc = col_info["description"]
            nullable = "NULL" if col_info.get("nullable", True) else "NOT NULL"
            
            line = f"  - {col_name} ({col_type}, {nullable}): {desc}"
            
            if "values" in col_info:
                vals = col_info["values"]
                if len(vals) <= 8:
                    values_str = ", ".join(f"'{v}'" for v in vals)
                else:
                    values_str = ", ".join(f"'{v}'" for v in vals[:5])
                    values_str += f" ... ({len(vals)} total)"
                line += f"\n    Allowed values: [{values_str}]"
            
            if "range" in col_info:
                line += f"\n    Range: {col_info['range'][0]} to {col_info['range'][1]}"
            
            lines.append(line)
        
        return "\n".join(lines)
    
    def get_column_names(self) -> List[str]:
        """Get list of all column names."""
        return list(self.columns.keys())
    
    def to_json(self) -> str:
        """Export schema as JSON for API responses."""
        return json.dumps({
            "table_name": "telemetry_data",
            "columns": self.columns,
            "row_count_hint": "100,000+"
        }, indent=2)


# =============================================================================
# Singleton schema instance
# =============================================================================

TELEMETRY_SCHEMA = NetworkTelemetrySchema()

# Export lists for data generation
NETWORK_TYPES = [e.value for e in NetworkType]
WIFI_FREQUENCIES = [e.value for e in WiFiFrequency]
ROAMING_LEVELS = [e.value for e in RoamingAggressiveness]
OVERALL_STATUSES = [e.value for e in OverallStatus]
HEALTH_TRENDS = [e.value for e in HealthTrend]
ZIA_STATES = [e.value for e in ZIAState]
OPERATING_SYSTEMS = [e.value for e in OperatingSystem]


if __name__ == "__main__":
    print(TELEMETRY_SCHEMA.get_sql_schema_description())
