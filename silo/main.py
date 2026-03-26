"""Silo — Unrivaled Agency OPS Agent CLI.

Usage:
    silo onboard              Onboard a new client (interactive)
    silo clients              List all clients and pipeline stages
    silo plan <client_id>     Generate 90-day strategy for a client
    silo content <client_id>  Generate monthly content calendar
    silo sop [--client-id]    Create standard operating procedures
    silo report <client_id>   Generate monthly performance report
    silo status <client_id>   Show detailed pipeline status
    silo run <client_id>      Drive full pipeline (auto-advances + HITL gates)
"""

from __future__ import annotations

import asyncio
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from silo.db.engine import init_db, get_session
from silo.utils.config import settings
from silo.utils.logging import setup_logging

app = typer.Typer(
    name="silo",
    help="Unrivaled Agency OPS Agent — AI-powered agency operations.",
    add_completion=False,
)
console = Console()


def _run(coro):
    """Helper: run an async coroutine from a sync Typer command."""
    return asyncio.run(coro)


def _print_header():
    console.print(Panel(
        f"[bold cyan]{settings.agency_name} — Agency OPS Agent[/bold cyan]\n"
        "[dim]Powered by Claude AI[/dim]",
        border_style="cyan",
        padding=(0, 2),
    ))


# ── silo onboard ──────────────────────────────────────────────────────────────

@app.command()
def onboard():
    """Onboard a new client interactively. Saves to database + Notion."""
    _print_header()
    console.print("[bold]Starting client onboarding…[/bold]\n")
    _run(_onboard())


async def _onboard():
    setup_logging()
    await init_db()
    async with get_session() as db:
        from silo.agents.onboarding import OnboardingAgent
        from silo.agents.base import AgentTask

        # Collect basic info upfront so the agent has context
        business_name = typer.prompt("Client business name")
        niche = typer.prompt("Client niche (e.g. 'fitness coaching for women 35–50')")
        platforms = typer.prompt("Platforms (comma-separated: instagram, tiktok, linkedin, etc.)")
        contact_email = typer.prompt("Primary contact email")

        agent = OnboardingAgent(db=db)
        task = AgentTask(
            prompt=(
                f"Onboard a new client for Unrivaled Agency.\n\n"
                f"Initial intake info collected:\n"
                f"- Business name: {business_name}\n"
                f"- Niche: {niche}\n"
                f"- Platforms: {platforms}\n"
                f"- Contact email: {contact_email}\n\n"
                f"Ask any clarifying questions needed, then create the client profile "
                f"in the database and update their Notion workspace."
            ),
            context={
                "business_name": business_name,
                "niche": niche,
                "platforms": platforms.split(","),
                "contact_email": contact_email,
            },
        )
        result = await agent.run(task)
        if result.success:
            console.print(f"\n[bold green]✅ {result.output}[/bold green]")
        else:
            console.print(f"\n[bold red]❌ Onboarding failed: {result.error}[/bold red]")


# ── silo clients ──────────────────────────────────────────────────────────────

@app.command()
def clients():
    """List all clients and their current pipeline stages."""
    _run(_clients())


async def _clients():
    setup_logging()
    await init_db()
    async with get_session() as db:
        from silo.tools.database import list_clients
        rows = await list_clients(db=db)

        if not rows:
            console.print("[yellow]No clients found. Run 'silo onboard' to add one.[/yellow]")
            return

        table = Table(title="Client Roster", show_header=True, header_style="bold cyan")
        table.add_column("Business", style="bold")
        table.add_column("Industry")
        table.add_column("Platforms")
        table.add_column("Tier")
        table.add_column("Pipeline Stage")
        table.add_column("ID", style="dim")

        for row in rows:
            table.add_row(
                row["business_name"],
                row["industry"],
                ", ".join(row.get("platforms", [])),
                row.get("service_tier", "—"),
                row.get("workflow_stage", "—"),
                row["id"][:8],
            )

        console.print(table)


# ── silo plan ─────────────────────────────────────────────────────────────────

@app.command()
def plan(client_id: str = typer.Argument(..., help="Client ID (from 'silo clients')")):
    """Generate a 90-day social media strategy for a client."""
    _print_header()
    _run(_plan(client_id))


async def _plan(client_id: str):
    setup_logging()
    await init_db()
    async with get_session() as db:
        from silo.agents.strategy import StrategyAgent
        from silo.agents.base import AgentTask

        agent = StrategyAgent(db=db)
        task = AgentTask(
            prompt=(
                f"Build a complete 90-day social media strategy for client ID: {client_id}. "
                f"Load their profile, analyze their niche and competitors, then create a Campaign "
                f"with content pillars, hashtag clusters, and posting schedule. "
                f"Save the strategy to the database and publish to Notion Deliverables."
            ),
            client_id=client_id,
        )
        result = await agent.run(task)
        if result.success:
            console.print(f"\n[bold green]✅ {result.output}[/bold green]")
        else:
            console.print(f"\n[bold red]❌ Strategy failed: {result.error}[/bold red]")


# ── silo content ──────────────────────────────────────────────────────────────

@app.command()
def content(client_id: str = typer.Argument(..., help="Client ID")):
    """Generate a month of social media posts for a client."""
    _print_header()
    _run(_content(client_id))


async def _content(client_id: str):
    setup_logging()
    await init_db()
    async with get_session() as db:
        from silo.agents.content import ContentAgent
        from silo.agents.base import AgentTask

        agent = ContentAgent(db=db)
        task = AgentTask(
            prompt=(
                f"Generate a full month of social media content for client ID: {client_id}. "
                f"Load their profile and approved campaign strategy. "
                f"Write posts for each platform following the content pillars, brand voice, and posting schedule. "
                f"Save all posts to the local database AND add them to the client's Weekly Content Plans in Notion."
            ),
            client_id=client_id,
        )
        result = await agent.run(task)
        if result.success:
            console.print(f"\n[bold green]✅ {result.output}[/bold green]")
        else:
            console.print(f"\n[bold red]❌ Content generation failed: {result.error}[/bold red]")


# ── silo sop ──────────────────────────────────────────────────────────────────

@app.command()
def sop(
    client_id: Optional[str] = typer.Option(None, "--client-id", "-c", help="Client ID for client-specific SOPs"),
    category: Optional[str] = typer.Option(None, "--category", help="SOP category to generate"),
):
    """Create standard operating procedures. Use --client-id for client-specific SOPs."""
    _print_header()
    _run(_sop(client_id, category))


async def _sop(client_id: Optional[str], category: Optional[str]):
    setup_logging()
    await init_db()
    async with get_session() as db:
        from silo.agents.sop import SOPAgent
        from silo.agents.base import AgentTask

        scope = f"client ID: {client_id}" if client_id else "the agency (agency-wide SOPs)"
        cat_note = f" Focus on category: {category}." if category else " Create the full SOP library (Onboarding, Content Approval, Reporting, Ad Launch, Crisis Comms)."

        agent = SOPAgent(db=db)
        task = AgentTask(
            prompt=(
                f"Create standard operating procedures for {scope}.{cat_note} "
                f"For each SOP: save to the database, export as Markdown to data/sops/, "
                f"and publish to Notion under the client's Deliverables → SOPs section."
            ),
            client_id=client_id,
        )
        result = await agent.run(task)
        if result.success:
            console.print(f"\n[bold green]✅ {result.output}[/bold green]")
        else:
            console.print(f"\n[bold red]❌ SOP creation failed: {result.error}[/bold red]")


# ── silo report ───────────────────────────────────────────────────────────────

@app.command()
def report(
    client_id: str = typer.Argument(..., help="Client ID"),
    period: str = typer.Option("", "--period", "-p", help="Reporting period, e.g. '2026-03'"),
):
    """Generate a monthly performance report for a client."""
    _print_header()
    _run(_report(client_id, period))


async def _report(client_id: str, period: str):
    setup_logging()
    await init_db()
    async with get_session() as db:
        from silo.agents.analytics import AnalyticsAgent
        from silo.agents.base import AgentTask
        from datetime import date

        if not period:
            today = date.today()
            period = f"{today.year}-{today.month - 1:02d}" if today.month > 1 else f"{today.year - 1}-12"

        agent = AnalyticsAgent(db=db)
        task = AgentTask(
            prompt=(
                f"Generate a monthly performance report for client ID: {client_id}, "
                f"reporting period: {period}. "
                f"Load their metrics history, analyze performance vs goals, write a narrative report "
                f"(Performance Summary → Platform Numbers → Top Posts → Insights → Recommendations → Goals). "
                f"Save to database, export to data/reports/, and publish to Notion under Reporting."
            ),
            client_id=client_id,
            context={"period": period},
        )
        result = await agent.run(task)
        if result.success:
            console.print(f"\n[bold green]✅ {result.output}[/bold green]")
        else:
            console.print(f"\n[bold red]❌ Report failed: {result.error}[/bold red]")


# ── silo status ───────────────────────────────────────────────────────────────

@app.command()
def status(client_id: str = typer.Argument(..., help="Client ID")):
    """Show detailed pipeline status and history for a client."""
    _run(_status(client_id))


async def _status(client_id: str):
    setup_logging()
    await init_db()
    async with get_session() as db:
        from silo.tools.database import get_client_profile, get_workflow_state
        from silo.orchestrator.workflow import WorkflowEngine

        client = await get_client_profile(client_id=client_id, db=db)
        if "error" in client:
            console.print(f"[red]{client['error']}[/red]")
            return

        ws = await get_workflow_state(client_id=client_id, db=db)
        engine = WorkflowEngine(db)

        console.print(Panel(
            f"[bold]{client['business_name']}[/bold] | {client['industry']}\n"
            f"Platforms: {', '.join(client.get('platforms', []))}\n"
            f"Tier: {client.get('service_tier', '—')} | Posts/mo: {client.get('monthly_post_count', '—')}",
            title="[cyan]Client Profile[/cyan]",
            border_style="cyan",
        ))

        if "error" not in ws:
            stage_label = engine.get_stage_display(ws["current_stage"])
            approval_note = " ⏳ Awaiting approval" if ws.get("pending_approval") else ""
            feedback_note = f"\n[yellow]Feedback: {ws['approval_feedback']}[/yellow]" if ws.get("approval_feedback") else ""

            console.print(Panel(
                f"Current stage: [bold cyan]{stage_label}[/bold cyan]{approval_note}\n"
                f"Entered: {ws.get('stage_entered_at', '—')}\n"
                f"History entries: {ws.get('history_count', 0)}"
                + feedback_note,
                title="[cyan]Pipeline Status[/cyan]",
                border_style="cyan",
            ))


# ── silo run ──────────────────────────────────────────────────────────────────

@app.command()
def run(client_id: str = typer.Argument(..., help="Client ID")):
    """Drive the full pipeline for a client (auto-advances + pauses for approvals)."""
    _print_header()
    _run(_run_pipeline(client_id))


async def _run_pipeline(client_id: str):
    setup_logging()
    await init_db()
    async with get_session() as db:
        from silo.orchestrator.agent import OrchestratorAgent
        from silo.tools.database import get_client_profile

        client = await get_client_profile(client_id=client_id, db=db)
        if "error" in client:
            console.print(f"[red]{client['error']}[/red]")
            return

        orchestrator = OrchestratorAgent(db=db)
        await orchestrator.run_client_pipeline(
            client_id=client_id,
            client_name=client["business_name"],
        )


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app()
