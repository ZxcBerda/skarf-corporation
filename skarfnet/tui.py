"""Textual terminal workspace shared by Windows and Termux."""
from __future__ import annotations
import asyncio
import csv
import io
import json
import os
import platform
import shutil
import sys
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Grid, Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, LoadingIndicator, Select, Static, TabbedContent, TabPane
from backend.database import DB_PATH, SessionLocal, init_db
from backend.models.models import Entity, Investigation, Link, Search
from skarfnet.config import load_settings
from skarfnet.search import SEARCH_TYPES, normalize_query, search

ACCENT = "#00d9ff"

class SkarfNetApp(App):
    """Local-first interactive OSINT dashboard."""
    TITLE = "SKARFNET CORPORATION"
    SUB_TITLE = "CROSS-PLATFORM INTELLIGENCE TERMINAL"
    CSS = """
    Screen { background: #080b12; color: #dce8f6; }
    Header { background: #0b111b; color: #00d9ff; height: 1; }
    Footer { background: #0b111b; color: #8292aa; }
    #masthead { height: 3; border: round #26354a; background: #0d1420; padding: 0 1; margin: 0 1; }
    #masthead-title { color: #00d9ff; text-style: bold; }
    #masthead-meta { color: #8292aa; }
    TabbedContent { height: 1fr; margin: 0 1; }
    Tabs { background: #0b111b; }
    Tab { color: #8a9ab1; }
    Tab.-active { color: #00d9ff; text-style: bold; }
    TabPane { padding: 1; }
    .pane-title { color: #00d9ff; text-style: bold; height: 1; margin-bottom: 1; }
    .muted { color: #8493a8; }
    .panel { border: round #26354a; background: #0e1623; padding: 1; margin-bottom: 1; }
    .panel-title { color: #a88cff; text-style: bold; height: 1; margin-bottom: 1; }
    #home-grid { grid-size: 2 2; grid-columns: 1fr 1fr; grid-rows: auto auto; grid-gutter: 1 1; height: auto; }
    #search-metrics { grid-size: 4; grid-columns: 1fr 1fr 1fr 1fr; height: 5; grid-gutter: 1; margin-bottom: 1; }
    .metric { border: round #26354a; background: #101a29; padding: 0 1; content-align: left middle; height: 5; }
    .metric-value { color: #00e5a0; text-style: bold; }
    #search-controls { layout: grid; grid-size: 4 1; grid-columns: 17 1fr 25 18; grid-gutter: 1; height: 3; margin-bottom: 1; }
    #query-input { width: 1fr; }
    Input, Select { background: #111b29; border: round #35445a; color: #e4edf7; height: 3; }
    Input:focus, Select:focus { border: round #00d9ff; }
    Button { background: #112539; border: round #00a9c7; color: #b7f4ff; min-width: 13; height: 3; }
    Button:hover { background: #153247; }
    Button.primary { background: #00d9ff; color: #05131b; text-style: bold; }
    #search-meta { color: #8392a8; height: 2; }
    #search-grid { grid-size: 2 1; grid-columns: 2fr 1fr; grid-gutter: 1; height: 1fr; }
    #results-table, #sources-table, #history-table, #cases-table { height: 1fr; min-height: 8; border: round #26354a; background: #0e1623; }
    DataTable > .datatable--header { background: #142033; color: #00d9ff; }
    DataTable > .datatable--cursor { background: #16344a; }
    #source-detail { border: round #26354a; background: #0e1623; padding: 1; height: 1fr; }
    #history-table { height: 1fr; }
    #case-controls { layout: grid; grid-size: 2 1; grid-columns: 1fr 16; height: 3; margin-bottom: 1; }
    #browser-controls { layout: grid; grid-size: 4 1; grid-columns: 1fr 16 16 20; height: 3; margin-bottom: 1; }
    #report-controls { layout: grid; grid-size: 3 1; grid-columns: 1fr 18 20; height: 3; margin-bottom: 1; }
    #system-grid { grid-size: 2 1; grid-columns: 1fr 1fr; grid-gutter: 1; height: auto; }
    LoadingIndicator { height: 1; color: #00d9ff; }
    .ok { color: #00e5a0; }
    .warn { color: #f6bc5e; }
    .bad { color: #ff667a; }
    .privacy-note { color: #f6bc5e; border: round #6e5124; padding: 1; margin-top: 1; }
    #home-grid.compact { grid-size: 1 4; grid-columns: 1fr; grid-rows: auto; }
    #search-metrics.compact { grid-size: 2 2; grid-columns: 1fr 1fr; height: 10; }
    #search-controls.compact { grid-size: 2 2; grid-columns: 1fr 1fr; height: 7; }
    #search-grid.compact { grid-size: 1 2; grid-columns: 1fr; grid-rows: 2fr 1fr; }
    #system-grid.compact { grid-size: 1 2; grid-columns: 1fr; }
    #case-controls.compact { grid-columns: 1fr 14; }
    #browser-controls.compact { grid-size: 2 2; grid-columns: 1fr 1fr; height: 7; }
    #report-controls.compact { grid-size: 2 2; grid-columns: 1fr 20; height: 7; }
    #masthead.compact { height: 2; }
    #masthead-meta.compact { display: none; }
    #query-input.compact { column-span: 2; }
    """
    BINDINGS = [
        Binding("ctrl+g", "focus_search", "Global search", priority=True),
        Binding("ctrl+1", "switch_tab('home-tab')", "Home", show=False),
        Binding("ctrl+2", "switch_tab('search-tab')", "Search", show=False),
        Binding("ctrl+3", "switch_tab('sources-tab')", "Sources", show=False),
        Binding("ctrl+4", "switch_tab('history-tab')", "History", show=False),
        Binding("ctrl+5", "switch_tab('cases-tab')", "Cases", show=False),
        Binding("ctrl+6", "switch_tab('system-tab')", "System", show=False),
        Binding("ctrl+7", "switch_tab('browser-tab')", "Browser", show=False),
        Binding("ctrl+8", "switch_tab('timeline-tab')", "Timeline", show=False),
        Binding("ctrl+9", "switch_tab('graph-tab')", "Graph", show=False),
        Binding("ctrl+r", "refresh_data", "Refresh"),
        Binding("q", "quit", "Quit", show=False),
    ]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="masthead"):
            yield Static("◈  SKARFNET CORPORATION", id="masthead-title")
            yield Static("  ● LOCAL WORKSPACE   /   PUBLIC SOURCES ONLY   /   OFFLINE-FIRST", id="masthead-meta")
        with TabbedContent(initial="home-tab"):
            with TabPane("⌂  COMMAND CENTER", id="home-tab"):
                yield Static("INTELLIGENCE OVERVIEW   /   LOCAL WORKSPACE", classes="pane-title")
                with Grid(id="search-metrics"):
                    yield Static("SEARCHES\n0", id="metric-searches", classes="metric")
                    yield Static("INVESTIGATIONS\n0", id="metric-cases", classes="metric")
                    yield Static("SOURCED FINDINGS\n0", id="metric-findings", classes="metric")
                    yield Static("STORAGE\nLOCAL", id="metric-storage", classes="metric")
                with Grid(id="home-grid"):
                    with Vertical(classes="panel"):
                        yield Static("◉  SYSTEM STATUS", classes="panel-title")
                        yield Static("Local database · ready", id="home-db")
                        yield Static("Shared search engine · ready", id="home-engine")
                        yield Static("Sources · public & attributed", id="home-sources")
                        yield Static("Network lookups run only when requested.", classes="muted")
                    with Vertical(classes="panel"):
                        yield Static("⌕  QUICK SEARCH", classes="panel-title")
                        yield Static("Ctrl+G to open Global Search. Choose a module and enter a public identifier.", classes="muted")
                        yield Button("OPEN GLOBAL SEARCH  →", id="home-search", classes="primary")
                    with Vertical(classes="panel"):
                        yield Static("◷  RECENT ACTIVITY", classes="panel-title")
                        yield Static("No local searches yet.", id="home-recent", classes="muted")
                    with Vertical(classes="panel"):
                        yield Static("⌘  WORKSPACE", classes="panel-title")
                        yield Static("Research is stored in the local SQLite database. No account or cloud sync is used.", classes="muted")
                        yield Static("Use Ctrl+5 to manage investigations.", classes="muted")
            with TabPane("⌕  GLOBAL SEARCH", id="search-tab"):
                yield Static("GLOBAL SEARCH   /   SHARED SEARCH ENGINE", classes="pane-title")
                with Grid(id="search-controls"):
                    yield Select([(x.upper(), x) for x in SEARCH_TYPES], value="domain", allow_blank=False, id="kind-select")
                    yield Input(placeholder="Domain, IP, username, email, URL…", id="query-input")
                    yield Select([("Unassigned", "")], value="", allow_blank=False, id="case-select")
                    yield Button("SEARCH  ↵", id="search-button", classes="primary")
                yield Static("Searches disclose their query to the named public providers. FIO and phone use public web/news indexes only; no private data brokers are queried.", id="search-meta")
                with Grid(id="search-grid"):
                    yield DataTable(id="results-table", cursor_type="row", zebra_stripes=True)
                    with Vertical(id="source-detail"):
                        yield Static("SOURCE PANEL", classes="panel-title")
                        yield Static("Select a result row to inspect its source, URL and retrieval time.", id="source-info", classes="muted")
                        yield LoadingIndicator(id="search-loading")
            with TabPane("▤  SOURCE MANAGER", id="sources-tab"):
                yield Static("SOURCE MANAGER   /   AVAILABILITY & REQUIREMENTS", classes="pane-title")
                yield DataTable(id="sources-table", cursor_type="row", zebra_stripes=True)
                yield Static("Optional API credentials are read from environment variables or a private .env file. Never paste secrets into search queries.", classes="privacy-note")
            with TabPane("◷  RESEARCH HISTORY", id="history-tab"):
                yield Static("RESEARCH HISTORY   /   LOCAL SQLITE", classes="pane-title")
                yield DataTable(id="history-table", cursor_type="row", zebra_stripes=True)
            with TabPane("⌁  TIMELINE", id="timeline-tab"):
                yield Static("INVESTIGATION TIMELINE   /   ORDERED EVENTS", classes="pane-title")
                yield DataTable(id="timeline-table", cursor_type="row", zebra_stripes=True)
            with TabPane("⌘  INTELLIGENCE GRAPH", id="graph-tab"):
                yield Static("INTELLIGENCE GRAPH   /   SAVED SOURCE RELATIONSHIPS", classes="pane-title")
                yield Static("Edges connect a searched entity to the source records returned for that query.", classes="muted")
                yield DataTable(id="graph-table", cursor_type="row", zebra_stripes=True)
            with TabPane("▧  REPORTS", id="reports-tab"):
                yield Static("REPORT GENERATOR   /   SOURCED FINDINGS", classes="pane-title")
                with Grid(id="report-controls"):
                    yield Select([("All investigations", "")], value="", allow_blank=False, id="report-case")
                    yield Select([("JSON", "json"), ("CSV", "csv")], value="json", allow_blank=False, id="report-format")
                    yield Button("EXPORT REPORT", id="export-report", classes="primary")
                yield Static("Reports include source, URL, confidence and retrieval time.", classes="muted")
                yield Static("Exports are written under the local SkarfNet data directory.", id="report-status")
            with TabPane("▣  INVESTIGATIONS", id="cases-tab"):
                yield Static("INVESTIGATION MANAGER   /   LOCAL PROJECTS", classes="pane-title")
                with Grid(id="case-controls"):
                    yield Input(placeholder="New investigation name…", id="case-name")
                    yield Button("＋ CREATE", id="create-case", classes="primary")
                yield DataTable(id="cases-table", cursor_type="row", zebra_stripes=True)
            with TabPane("◉  BROWSER CENTER", id="browser-tab"):
                yield Static("BROWSER CENTER   /   OPEN & SAVE RESEARCH LINKS", classes="pane-title")
                with Grid(id="browser-controls"):
                    yield Input(placeholder="https://public-source.example/", id="browser-url")
                    yield Button("OPEN LINK", id="open-link")
                    yield Button("SAVE LINK", id="save-link", classes="primary")
                    yield Button("LAUNCH FIREFOX", id="launch-firefox")
                yield Static("On Android, links open with termux-open-url when available. URLs are not fetched by SkarfNet.", classes="privacy-note")
                yield DataTable(id="links-table", cursor_type="row", zebra_stripes=True)
            with TabPane("⚙  SYSTEM & SETTINGS", id="system-tab"):
                yield Static("SYSTEM INFORMATION   /   PRIVACY STATUS", classes="pane-title")
                with Grid(id="system-grid"):
                    with Vertical(classes="panel"):
                        yield Static("⌘  RUNTIME", classes="panel-title")
                        yield Static("Loading platform information…", id="system-info")
                    with Vertical(classes="panel"):
                        yield Static("⛨  PRIVACY SCOPE", classes="panel-title")
                        yield Static("Network checks are opt-in. The terminal cannot reliably inspect browser WebRTC.", classes="muted")
                        yield Button("CHECK PUBLIC IP & DNS", id="privacy-button")
                        yield Static("No check has been run.", id="privacy-result", classes="muted")
                yield Static("SkarfNet does not promise anonymity. Public lookups disclose queries to the named providers.", classes="privacy-note")
        yield Footer()

    def on_mount(self) -> None:
        init_db()
        for table_id, columns in {
            "results-table": ("#", "SOURCE", "FINDING", "CONFIDENCE"),
            "sources-table": ("SOURCE", "STATUS", "MODULE", "AUTH / NOTES"),
            "history-table": ("WHEN", "TYPE", "QUERY", "RESULTS", "INVESTIGATION"),
            "cases-table": ("ID", "INVESTIGATION", "STATUS", "CREATED"),
            "links-table": ("LABEL", "URL", "SAVED"),
            "timeline-table": ("TIME", "EVENT", "SOURCE COUNT", "INVESTIGATION"),
            "graph-table": ("FROM", "RELATION", "TO", "SOURCE"),
        }.items():
            table = self.query_one(f"#{table_id}", DataTable)
            table.add_columns(*columns)
        self.query_one("#search-loading", LoadingIndicator).display = False
        self.refresh_data()
        self.refresh_sources()
        self.refresh_system()
        self.refresh_links()
        self.refresh_timeline()
        self.refresh_graph()

    def on_resize(self, event) -> None:
        compact = event.size.width < 85
        for selector in ("#home-grid", "#search-metrics", "#search-controls", "#search-grid", "#system-grid", "#case-controls", "#browser-controls", "#report-controls", "#masthead", "#masthead-meta", "#query-input"):
            widget = self.query_one(selector)
            widget.set_class(compact, "compact")

    def action_focus_search(self) -> None:
        self.action_switch_tab("search-tab")
        self.query_one("#query-input", Input).focus()

    def action_switch_tab(self, tab_id: str) -> None:
        self.query_one(TabbedContent).active = tab_id
        if tab_id == "history-tab": self.refresh_history()
        if tab_id == "cases-tab": self.refresh_cases()
        if tab_id == "browser-tab": self.refresh_links()
        if tab_id == "timeline-tab": self.refresh_timeline()
        if tab_id == "graph-tab": self.refresh_graph()
        if tab_id == "reports-tab": self.refresh_report_cases()

    def action_refresh_data(self) -> None:
        self.refresh_data()
        self.refresh_history()
        self.refresh_cases()
        self.refresh_timeline()
        self.refresh_graph()
        self.refresh_report_cases()
        self.notify("Local workspace refreshed", severity="information", timeout=2)

    def refresh_data(self) -> None:
        with SessionLocal() as db:
            searches = db.query(Search).count()
            cases = db.query(Investigation).count()
            findings = db.query(Entity).count()
            latest = db.query(Search).order_by(Search.created_at.desc()).limit(3).all()
            recent = "\n".join(f"{s.kind.upper():<8} {s.query[:38]} · {len(s.results)} result(s)" for s in latest) or "No local searches yet."
        self.query_one("#metric-searches", Static).update(f"[bold #00d9ff]SEARCHES[/]\n{searches}")
        self.query_one("#metric-cases", Static).update(f"[bold #a88cff]INVESTIGATIONS[/]\n{cases}")
        self.query_one("#metric-findings", Static).update(f"[bold #00e5a0]SOURCED FINDINGS[/]\n{findings}")
        self.query_one("#metric-storage", Static).update("[bold #f6bc5e]STORAGE[/]\nLOCAL")
        self.query_one("#home-recent", Static).update(recent)
        self.refresh_history()
        self.refresh_cases()
        self.refresh_timeline()
        self.refresh_graph()

    def refresh_history(self) -> None:
        table = self.query_one("#history-table", DataTable)
        table.clear()
        with SessionLocal() as db:
            rows = db.query(Search).order_by(Search.created_at.desc()).limit(150).all()
            for s in rows:
                case = db.get(Investigation, s.investigation_id) if s.investigation_id else None
                table.add_row(s.created_at.strftime("%Y-%m-%d %H:%M") if s.created_at else "—", s.kind.upper(), s.query, str(len(s.results)), case.name if case else "—")

    def refresh_timeline(self) -> None:
        table = self.query_one("#timeline-table", DataTable)
        table.clear()
        with SessionLocal() as db:
            for s in db.query(Search).order_by(Search.created_at.desc()).limit(200):
                case = db.get(Investigation, s.investigation_id) if s.investigation_id else None
                table.add_row(s.created_at.strftime("%Y-%m-%d %H:%M:%S") if s.created_at else "—", f"{s.kind.upper()} · {s.query}", str(len(s.results)), case.name if case else "—")

    def refresh_graph(self) -> None:
        table = self.query_one("#graph-table", DataTable)
        table.clear()
        with SessionLocal() as db:
            for s in db.query(Search).order_by(Search.created_at.desc()).limit(100):
                for e in s.results:
                    table.add_row(f"{s.kind.upper()}: {s.query}", "returned by", e.title, e.source_name)

    def refresh_report_cases(self) -> None:
        with SessionLocal() as db:
            choices = [(x.name, str(x.id)) for x in db.query(Investigation).order_by(Investigation.name).all()]
        control = self.query_one("#report-case", Select)
        current = control.value
        control.set_options([("All investigations", ""), *choices])
        control.value = current if current in ["", *(v for _, v in choices)] else ""

    def export_report(self) -> None:
        investigation = self.query_one("#report-case", Select).value
        format_name = str(self.query_one("#report-format", Select).value)
        with SessionLocal() as db:
            query = db.query(Search).order_by(Search.created_at.asc())
            if investigation:
                query = query.filter(Search.investigation_id == int(investigation))
            rows = []
            for s in query.all():
                case = db.get(Investigation, s.investigation_id) if s.investigation_id else None
                for e in s.results:
                    rows.append({"search_type": s.kind, "query": s.query, "title": e.title, "summary": e.summary, "source": e.source_name, "url": e.url, "confidence": e.confidence, "retrieved_at": e.created_at.isoformat() if e.created_at else "", "investigation": case.name if case else ""})
        outdir = DB_PATH.parent / "exports"
        outdir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = outdir / f"skarfnet-report-{stamp}.{format_name}"
        if format_name == "csv":
            output = io.StringIO(newline="")
            names = list(rows[0]) if rows else ["search_type", "query", "title", "summary", "source", "url", "confidence", "retrieved_at", "investigation"]
            writer = csv.DictWriter(output, fieldnames=names)
            writer.writeheader(); writer.writerows(rows)
            path.write_text(output.getvalue(), encoding="utf-8-sig")
        else:
            path.write_text(json.dumps({"generated_at": datetime.now().astimezone().isoformat(), "results": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
        self.query_one("#report-status", Static).update(f"Exported {len(rows)} sourced finding(s): {path}")
        self.notify("Report exported locally", timeout=3)

    def refresh_cases(self) -> None:
        table = self.query_one("#cases-table", DataTable)
        table.clear()
        with SessionLocal() as db:
            cases = db.query(Investigation).order_by(Investigation.updated_at.desc()).all()
            for item in cases:
                table.add_row(str(item.id), item.name, item.status.upper(), item.created_at.strftime("%Y-%m-%d") if item.created_at else "—")
            choices = [(item.name, str(item.id)) for item in cases]
        select = self.query_one("#case-select", Select)
        current = select.value
        select.set_options([("Unassigned", ""), *choices])
        if current in ["", *(v for _, v in choices)]:
            select.value = current

    def refresh_sources(self) -> None:
        table = self.query_one("#sources-table", DataTable)
        settings = load_settings()
        rows = [
            ("IANA RDAP", "READY", "Domain / IP / email domain", "Public endpoint · no key"),
            ("Google Public DNS", "READY", "Domain / email domain", "Public endpoint · no key"),
            ("crt.sh", "READY", "Domain / URL host", "Public CT search · no key"),
            ("Public web search", "READY", "Names / phones / usernames / email mentions", "Bing RSS with DuckDuckGo fallback; indexed pages only"),
            ("RIPEstat", "READY" if settings.ripestat_use_authorized else "OPT-IN", "IP / ASN", "Free service terms restrict use to noncommercial applications"),
            ("GLEIF", "READY", "Organization", "Public LEI records · CC0 data"),
            ("GDELT", "READY", "Public mentions", "Public news search · no key"),
            ("URLScan", "READY" if settings.urlscan_api_key else "KEY NEEDED", "Visual / URL", "Archived search only; no scan submission"),
            ("AbuseIPDB", "READY" if settings.abuseipdb_api_key else "KEY NEEDED", "IP reputation", "User key · quotas apply"),
            ("VirusTotal", "READY" if settings.virustotal_api_key and settings.virustotal_use_authorized else "KEY + PLAN", "Domain / IP / URL", "Only call when the account plan permits this use"),
            ("Shodan", "READY" if settings.shodan_api_key else "KEY NEEDED", "IP / host", "User key · account quotas apply"),
            ("Censys", "READY" if settings.censys_api_token else "KEY NEEDED", "IP / host", "User PAT · free access depends on plan"),
            ("Sherlock", "NOT INTEGRATED", "Username", "Optional upstream MIT project; no automatic install"),
        ]
        table.clear()
        for row in rows:
            table.add_row(*row)

    def refresh_system(self) -> None:
        terminal = shutil.get_terminal_size((80, 24))
        info = (f"Platform: {platform.platform()}\nPython: {sys.version.split()[0]}\n"
                f"Architecture: {platform.machine()}\nTerminal: {terminal.columns} × {terminal.lines}\n"
                f"Database: {DB_PATH}\nData directory: {DB_PATH.parent}\n"
                f"Virtual environment: {'yes' if sys.prefix != sys.base_prefix else 'no'}")
        self.query_one("#system-info", Static).update(info)

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "home-search":
            self.action_focus_search()
        elif event.button.id == "search-button":
            self.run_search()
        elif event.button.id == "export-report":
            self.export_report()
        elif event.button.id == "create-case":
            self.create_case()
        elif event.button.id == "privacy-button":
            self.run_privacy_check()
        elif event.button.id == "open-link":
            self.open_link()
        elif event.button.id == "save-link":
            self.save_link()
        elif event.button.id == "launch-firefox":
            self.launch_firefox()

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "query-input":
            self.run_search()

    def _checked_url(self) -> str | None:
        value = self.query_one("#browser-url", Input).value.strip()
        if not value:
            self.notify("Enter a public HTTP(S) URL", severity="warning")
            return None
        candidate = value if "://" in value else "https://" + value
        parsed = urlparse(candidate)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            self.notify("Only public HTTP(S) links without embedded credentials are supported", severity="error")
            return None
        return candidate

    def open_link(self) -> None:
        url = self._checked_url()
        if not url:
            return
        if sys.platform.startswith("android") and shutil.which("termux-open-url"):
            import subprocess
            subprocess.Popen(["termux-open-url", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(url)
        self.notify("Opened link with the system browser", timeout=3)

    def launch_firefox(self) -> None:
        if os.name == "nt":
            candidates = [shutil.which("firefox")]
            for root in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)")):
                if root:
                    candidates.append(str(Path(root) / "Mozilla Firefox" / "firefox.exe"))
            executable = next((p for p in candidates if p and Path(p).is_file()), None)
            if executable:
                import subprocess
                subprocess.Popen([executable], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.notify("Firefox launched")
            else:
                self.notify("Firefox was not found", severity="warning")
        elif sys.platform.startswith("android"):
            self.notify("Android uses the system browser; Firefox desktop controls are unavailable", severity="information")
        else:
            self.notify("Use the Browser Center link action to open the system browser", severity="information")

    def save_link(self) -> None:
        url = self._checked_url()
        if not url:
            return
        with SessionLocal() as db:
            db.add(Link(url=url, label=urlparse(url).hostname or url, kind="terminal"))
            db.commit()
        self.refresh_links()
        self.notify("Research link saved locally")

    def refresh_links(self) -> None:
        table = self.query_one("#links-table", DataTable)
        table.clear()
        with SessionLocal() as db:
            for item in db.query(Link).order_by(Link.created_at.desc()).limit(100):
                table.add_row(item.label or item.url, item.url, item.created_at.strftime("%Y-%m-%d %H:%M") if item.created_at else "—")

    @work(exclusive=True, group="search")
    async def run_search(self) -> None:
        kind = str(self.query_one("#kind-select", Select).value)
        query = self.query_one("#query-input", Input).value.strip()
        case_value = self.query_one("#case-select", Select).value
        if not query:
            self.notify("Enter a search term", severity="warning")
            self.query_one("#query-input", Input).focus()
            return
        self.query_one("#search-loading", LoadingIndicator).display = True
        self.query_one("#search-meta", Static).update(f"[bold #00d9ff]SEARCHING {kind.upper()}[/] · waiting for attributed public sources…")
        table = self.query_one("#results-table", DataTable)
        table.clear()
        try:
            results = await asyncio.to_thread(asyncio.run, search(kind, query))
            saved_query = normalize_query(kind, query)[1]
            with SessionLocal() as db:
                item = Search(kind=kind, query=saved_query, investigation_id=int(case_value) if case_value else None)
                for result in results:
                    item.results.append(Entity(kind=kind, value=result["title"], title=result["title"], summary=result["summary"], source_name=result["source_name"], url=result["url"], confidence=result["confidence"]))
                db.add(item)
                db.commit()
            timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
            for index, result in enumerate(results, 1):
                table.add_row(str(index), result["source_name"], result["title"], f"{result['confidence']:.0f}%")
            if results:
                self.query_one("#search-meta", Static).update(f"{len(results)} sourced result(s) · retrieved {timestamp} · query saved locally")
            else:
                self.query_one("#search-meta", Static).update(f"No indexed public results · retrieved {timestamp} · this does not prove the information is absent")
            self.query_one("#source-info", Static).update("Select a result row to inspect provenance.")
            self.refresh_data()
            self.notify(f"Search complete · {len(results)} result(s)", severity="information" if results else "warning", timeout=4)
        except Exception as exc:
            self.query_one("#search-meta", Static).update(f"[bold #ff667a]LOOKUP FAILED[/] · {exc}")
        finally:
            self.query_one("#search-loading", LoadingIndicator).display = False

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id != "results-table" or event.cursor_row is None:
            return
        row = event.data_table.get_row_at(event.cursor_row)
        index = int(str(row[0])) - 1
        try:
            with SessionLocal() as db:
                item = db.query(Search).order_by(Search.created_at.desc()).first()
                if item and 0 <= index < len(item.results):
                    e = item.results[index]
                    self.query_one("#source-info", Static).update(f"SOURCE\n{e.source_name}\n\nFINDING\n{e.title}\n\nCONFIDENCE\n{e.confidence:.0f}%\n\nRETRIEVED\n{e.created_at}\n\nURL\n{e.url}\n\n{e.summary}")
        except Exception:
            pass

    def create_case(self) -> None:
        name = self.query_one("#case-name", Input).value.strip()
        if not name:
            self.notify("Enter an investigation name", severity="warning")
            return
        with SessionLocal() as db:
            item = Investigation(name=name[:120], description="")
            db.add(item)
            db.commit()
        self.query_one("#case-name", Input).value = ""
        self.refresh_data()
        self.notify(f"Investigation created: {name}", severity="information")

    @work(exclusive=True, group="privacy")
    async def run_privacy_check(self) -> None:
        target = self.query_one("#privacy-result", Static)
        target.update("Checking public IP and DNS using public endpoints…")
        async def do_check():
            import httpx
            timeout = 8.0
            async with httpx.AsyncClient(timeout=timeout) as client:
                ip_response = await client.get("https://api.ipify.org?format=json")
                ip_response.raise_for_status()
                dns_response = await client.get("https://dns.google/resolve", params={"name": "example.com", "type": "A"})
                dns_response.raise_for_status()
                ip = ip_response.json().get("ip", "unknown")
                answer = next((x.get("data") for x in dns_response.json().get("Answer", [])), "No DNS answer")
                return ip, answer
        try:
            ip, answer = await asyncio.to_thread(asyncio.run, do_check())
            target.update(f"Public IP: {ip}\nDNS example.com: {answer}\nWebRTC / VPN state: not reliably verifiable from this terminal.")
            with SessionLocal() as db:
                from backend.models.models import PrivacyLog
                db.add(PrivacyLog(summary=f"Terminal connection check: public IP {ip}; DNS response received"))
                db.commit()
        except Exception as exc:
            target.update(f"Connection check unavailable: {exc}")


def run() -> None:
    SkarfNetApp().run()
