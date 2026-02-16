"""
SQL RAG Console Application
============================
Interactive console for querying telemetry data using natural language.
Demonstrates Text-to-SQL RAG with Microsoft Agent Framework.

Usage:
    python console_app.py --file telemetry_100k.jsonl
    python console_app.py --from-table
"""

import argparse
import json
import os
import sys
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.syntax import Syntax
from rich.markdown import Markdown
from rich.prompt import Prompt

from sql_rag_agent import SQLRAGAgent, Config

# =============================================================================
# Console Setup
# =============================================================================

console = Console()


def print_header():
    """Print application header."""
    console.print()
    console.print(Panel.fit(
        "[bold cyan]SQL RAG Telemetry Agent[/bold cyan]\n"
        "[dim]Natural Language to SQL for Telemetry Data[/dim]",
        border_style="cyan"
    ))
    console.print()


def print_help():
    """Print available commands."""
    help_text = """
[bold]Available Commands:[/bold]
  [cyan]help[/cyan]     - Show this help message
  [cyan]schema[/cyan]   - Show the data schema
  [cyan]stats[/cyan]    - Show data statistics
  [cyan]sample[/cyan]   - Show sample data
  [cyan]sql[/cyan]      - Execute raw SQL (e.g., "sql SELECT COUNT(*) FROM telemetry_data")
  [cyan]clear[/cyan]    - Clear the screen
  [cyan]exit[/cyan]     - Exit the application

[bold]Example Questions:[/bold]
  - How many devices are in Critical status?
  - Show me the top 10 devices with highest CPU usage
  - What is the average memory usage by department?
  - List all devices in Central India with status Warning
  - How many events occurred in the last 7 days?
  - Which applications have the most critical alerts?
"""
    console.print(Panel(help_text, title="Help", border_style="blue"))


def print_schema(agent: SQLRAGAgent):
    """Print the data schema."""
    schema = agent.get_schema()
    console.print(Panel(schema, title="Data Schema", border_style="green"))


def print_stats(agent: SQLRAGAgent):
    """Print data statistics."""
    stats = agent.get_stats()
    table = Table(title="Data Statistics")
    table.add_column("Property", style="cyan")
    table.add_column("Value", style="green")
    
    for key, value in stats.items():
        table.add_row(str(key), str(value))
    
    console.print(table)


def print_sample(agent: SQLRAGAgent, n: int = 5):
    """Print sample data."""
    sample = agent.backend.get_sample_data(n)
    
    if sample.empty:
        console.print("[yellow]No data loaded[/yellow]")
        return
    
    # Show limited columns for readability
    display_cols = [
        "Hostname", "DeviceType", "Status", "Location", 
        "CPUPercent", "MemoryPercent", "EventType"
    ]
    display_cols = [c for c in display_cols if c in sample.columns]
    
    table = Table(title=f"Sample Data ({n} rows)")
    for col in display_cols:
        table.add_column(col)
    
    for _, row in sample[display_cols].iterrows():
        table.add_row(*[str(v)[:30] for v in row])
    
    console.print(table)


def execute_raw_sql(agent: SQLRAGAgent, sql: str):
    """Execute raw SQL and display results."""
    try:
        results = agent.backend.execute_sql(sql, 20)
        
        if results.empty:
            console.print("[yellow]No results[/yellow]")
            return
        
        table = Table(title="Query Results")
        for col in results.columns:
            table.add_column(str(col))
        
        for _, row in results.iterrows():
            table.add_row(*[str(v)[:50] for v in row])
        
        console.print(table)
        console.print(f"[dim]Showing {len(results)} rows[/dim]")
        
    except Exception as e:
        console.print(f"[red]SQL Error: {e}[/red]")


def process_question(agent: SQLRAGAgent, question: str):
    """Process a natural language question."""
    
    with console.status("[cyan]Thinking...[/cyan]"):
        result = agent.query(question)
    
    # Display generated SQL
    if result.get("sql"):
        console.print("\n[bold cyan]Generated SQL:[/bold cyan]")
        console.print(Syntax(result["sql"], "sql", theme="monokai"))
    
    # Display error if any
    if result.get("error"):
        console.print(f"\n[red]Error: {result['error']}[/red]")
    
    # Display response
    if result.get("response"):
        console.print("\n[bold green]Answer:[/bold green]")
        console.print(Panel(result["response"], border_style="green"))
    
    # Show row count
    if result.get("row_count"):
        console.print(f"[dim]Query returned {result['row_count']} rows[/dim]")


# =============================================================================
# Main Application Loop
# =============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="SQL RAG Console - Query telemetry data with natural language"
    )
    parser.add_argument(
        "-f", "--file",
        type=str,
        help="Load data from JSONL file"
    )
    parser.add_argument(
        "--from-table",
        action="store_true",
        help="Load data from Azure Table Storage"
    )
    parser.add_argument(
        "--table-name",
        type=str,
        default="TelemetrySQLRAG",
        help="Azure Table name (default: TelemetrySQLRAG)"
    )
    parser.add_argument(
        "--storage-account",
        type=str,
        default=os.getenv("STORAGE_ACCOUNT", "your-storage-account"),
        help="Storage account name (or set STORAGE_ACCOUNT env var)"
    )
    parser.add_argument(
        "--backend",
        type=str,
        choices=["pandas", "duckdb"],
        default="pandas",
        help="Data backend: pandas (in-memory) or duckdb (on-disk)"
    )
    parser.add_argument(
        "--connection-string",
        type=str,
        help="Azure Storage connection string (optional)"
    )
    
    args = parser.parse_args()
    
    # Print header
    print_header()
    
    # Create configuration
    config = Config(
        storage_account=args.storage_account,
        table_name=args.table_name,
        connection_string=args.connection_string,
        backend=args.backend
    )
    
    # Initialize agent
    agent = SQLRAGAgent(config)
    
    try:
        console.print("[cyan]Initializing agent...[/cyan]")
        agent.initialize()
        
        # Load data
        if args.file:
            if not Path(args.file).exists():
                console.print(f"[red]File not found: {args.file}[/red]")
                console.print("[yellow]Run 'python generate_data.py' first to generate test data.[/yellow]")
                sys.exit(1)
            
            row_count = agent.load_data_from_file(args.file)
        elif args.from_table:
            row_count = agent.load_data_from_table()
        else:
            # Default to file if it exists
            default_file = "telemetry_100k.jsonl"
            if Path(default_file).exists():
                console.print(f"[yellow]Loading from default file: {default_file}[/yellow]")
                row_count = agent.load_data_from_file(default_file)
            else:
                console.print("[red]No data source specified.[/red]")
                console.print("Use --file <path> or --from-table")
                console.print("Or run 'python generate_data.py' to create test data.")
                sys.exit(1)
        
        console.print(f"[green]✓ Loaded {row_count:,} records[/green]")
        console.print()
        console.print("[dim]Type 'help' for commands or enter a question.[/dim]")
        console.print()
        
        # Main loop
        while True:
            try:
                user_input = Prompt.ask("[bold cyan]You[/bold cyan]")
                user_input = user_input.strip()
                
                if not user_input:
                    continue
                
                # Handle commands
                cmd = user_input.lower()
                
                if cmd in ["exit", "quit", "q"]:
                    console.print("[dim]Goodbye![/dim]")
                    break
                
                elif cmd == "help":
                    print_help()
                
                elif cmd == "schema":
                    print_schema(agent)
                
                elif cmd == "stats":
                    print_stats(agent)
                
                elif cmd == "sample":
                    print_sample(agent)
                
                elif cmd == "clear":
                    console.clear()
                    print_header()
                
                elif cmd.startswith("sql "):
                    sql = user_input[4:].strip()
                    execute_raw_sql(agent, sql)
                
                else:
                    # Process as natural language question
                    process_question(agent, user_input)
                
                console.print()
                
            except KeyboardInterrupt:
                console.print("\n[dim]Use 'exit' to quit[/dim]")
            
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        import traceback
        console.print(traceback.format_exc())
        sys.exit(1)
    
    finally:
        agent.close()


if __name__ == "__main__":
    main()
