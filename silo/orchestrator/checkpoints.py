"""ApprovalGate — pauses the pipeline for human review at key checkpoints.

In CLI mode: displays a Rich panel of the artifact summary and prompts the user
to Approve, Reject, or provide Feedback. The decision is stored in the DB and
returned to the calling code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table
from sqlalchemy.ext.asyncio import AsyncSession

from silo.orchestrator.workflow import WorkflowEngine
from silo.models.workflow_state import WorkflowStage
from silo.utils.logging import get_logger

logger = get_logger(__name__)
console = Console()


@dataclass
class ApprovalResult:
    decision: Literal["approved", "rejected", "feedback"]
    feedback: str = ""

    @property
    def approved(self) -> bool:
        return self.decision == "approved"


class ApprovalGate:
    """Handles HITL approval checkpoints in the CLI."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.engine = WorkflowEngine(db)

    async def request_and_wait(
        self,
        client_id: str,
        stage: str,
        summary: str,
        artifact_lines: list[tuple[str, str]] | None = None,
    ) -> ApprovalResult:
        """
        Display the approval prompt and wait for human input.

        Args:
            client_id:      The client being reviewed
            stage:          Current stage (e.g. "strategy_review")
            summary:        One-paragraph plain-English description of what was created
            artifact_lines: Optional list of (label, value) rows for a summary table
        """
        # ── Display ────────────────────────────────────────────────────────────
        stage_label = self.engine.get_stage_display(stage)
        console.print()
        console.print(Panel(
            f"[bold cyan]{stage_label}[/bold cyan]\n\n{summary}",
            title="[bold yellow]⏸  Human Approval Required[/bold yellow]",
            border_style="yellow",
            padding=(1, 2),
        ))

        if artifact_lines:
            table = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
            table.add_column("Item", style="cyan", no_wrap=True)
            table.add_column("Details")
            for label, value in artifact_lines:
                table.add_row(label, value)
            console.print(table)
            console.print()

        # ── Prompt ─────────────────────────────────────────────────────────────
        console.print("[dim]Options: [A]pprove  [R]eject  [F]eedback[/dim]")
        choice = Prompt.ask(
            "[bold]Your decision[/bold]",
            choices=["a", "A", "r", "R", "f", "F"],
            default="A",
        ).lower()

        if choice == "a":
            await self.engine.record_approval(client_id)
            console.print("[bold green]✅ Approved. Pipeline continues.[/bold green]\n")
            logger.info("approval_gate", client_id=client_id, stage=stage, decision="approved")
            return ApprovalResult(decision="approved")

        elif choice == "r":
            feedback = Prompt.ask("[red]Reason for rejection[/red]")
            await self.engine.record_rejection(client_id, feedback)
            console.print("[bold red]❌ Rejected. Stage will be re-run.[/bold red]\n")
            logger.info("approval_gate", client_id=client_id, stage=stage, decision="rejected")
            return ApprovalResult(decision="rejected", feedback=feedback)

        else:  # feedback
            feedback = Prompt.ask("[yellow]Your feedback / requested changes[/yellow]")
            await self.engine.record_rejection(client_id, feedback)
            console.print("[bold yellow]💬 Feedback recorded. Stage will re-run with your notes.[/bold yellow]\n")
            logger.info("approval_gate", client_id=client_id, stage=stage, decision="feedback")
            return ApprovalResult(decision="feedback", feedback=feedback)

    def show_progress(self, client_name: str, stage: str, message: str) -> None:
        """Display a progress update for an in-progress stage."""
        console.print(f"[bold cyan]▶ {client_name}[/bold cyan] [{stage}] {message}")

    def show_success(self, message: str) -> None:
        console.print(f"[bold green]✅ {message}[/bold green]")

    def show_error(self, message: str) -> None:
        console.print(f"[bold red]❌ {message}[/bold red]")
