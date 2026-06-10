"""Utilitários de log e relatório de progresso."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.text import Text

console = Console()


def section(title: str) -> None:
    """Imprime um cabeçalho de seção."""
    console.print()
    console.rule(f"[bold blue]{title}[/bold blue]")


def success(message: str) -> None:
    console.print(f"[bold green]✓[/bold green] {message}")


def warning(message: str) -> None:
    console.print(f"[bold yellow]⚠[/bold yellow] {message}")


def error(message: str) -> None:
    console.print(f"[bold red]✗[/bold red] {message}")


def info(message: str) -> None:
    console.print(f"[dim]ℹ[/dim] {message}")


def confirm(message: str, default: bool = False, force: bool = False) -> bool:
    """Pede confirmação ao usuário, a menos que force=True."""
    if force:
        return True
    answer = console.input(f"{message} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes", "s", "sim")


def make_progress(description: str, total: Optional[int] = None) -> Progress:
    """Cria uma barra de progresso Rich."""
    columns = [
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
    ]
    if total is None:
        # Remove BarColumn e percentual para tarefas indeterminadas
        columns = [
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            TimeElapsedColumn(),
        ]
    return Progress(*columns, console=console)


def print_summary(report: dict) -> None:
    """Exibe um painel de resumo ao final da execução."""
    lines = [f"[cyan]{k}:[/cyan] {v}" for k, v in report.items()]
    panel = Panel(
        "\n".join(lines),
        title=f"Resumo do clone — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        border_style="green" if report.get("status") == "ok" else "red",
    )
    console.print(panel)
