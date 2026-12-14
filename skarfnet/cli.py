"""SkarfNet CLI entry point."""
import asyncio
import typer
from rich.console import Console
from rich.table import Table
from rich import box
from skarfnet import __version__
from skarfnet.search import SEARCH_TYPES, normalize_query, search
from backend.database import SessionLocal, init_db
from backend.models.models import Search, Entity
from skarfnet.tui import run as run_tui

app = typer.Typer(help="SKARFNET CORPORATION — cross-platform intelligence terminal", no_args_is_help=False, add_completion=False)
console = Console()

@app.callback(invoke_without_command=True)
def main(ctx: typer.Context, version: bool = typer.Option(False, "--version", help="Show version")):
    if version:
        console.print(f"[bold cyan]SKARFNET CORPORATION[/] v{__version__}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        run_tui()

@app.command("search")
def search_cmd(kind: str = typer.Argument(..., help=f"Module: {', '.join(SEARCH_TYPES)}"), query: str = typer.Argument(..., help="Value to look up")):
    """Run one sourced public lookup without opening the interactive UI."""
    try:
        results = asyncio.run(search(kind.lower(), query))
    except Exception as exc:
        console.print(f"[bold red]Lookup failed:[/] {exc}")
        raise typer.Exit(2)
    table = Table(title=f"SKARFNET / {kind.upper()}", box=box.ROUNDED, border_style="cyan")
    table.add_column("SOURCE", style="cyan", max_width=24)
    table.add_column("FINDING", style="white")
    table.add_column("CONFIDENCE", style="green", justify="right")
    for result in results:
        table.add_row(result["source_name"], result["title"] + "\n" + result["summary"], f"{result['confidence']:.0f}%")
    console.print(table)
    init_db()
    saved_kind, saved_query = normalize_query(kind.lower(), query)
    with SessionLocal() as db:
        record = Search(kind=kind.lower(), query=saved_query)
        for result in results:
            record.results.append(Entity(kind=kind.lower(), value=result["title"], title=result["title"], summary=result["summary"], source_name=result["source_name"], url=result["url"], confidence=result["confidence"]))
        db.add(record)
        db.commit()
    if not results:
        console.print("[yellow]No results returned by the queried public sources.[/]")

@app.command()
def system():
    """Show platform and local data-store details."""
    import platform, sys
    from rich.panel import Panel
    from backend.database import DB_PATH
    console.print(Panel(f"[cyan]Platform[/]  {platform.platform()}\n[cyan]Python[/]    {sys.version.split()[0]}\n[cyan]Arch[/]      {platform.machine()}\n[cyan]Database[/]  {DB_PATH}\n[cyan]Privacy[/]   Local SQLite; public lookups disclose queries to named providers.", title="SKARFNET SYSTEM", border_style="cyan"))

if __name__ == "__main__":
    app()
