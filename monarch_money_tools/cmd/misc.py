from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Annotated

import typer

from ._utils import _format_amount, console, exit_with_file_error, run_async


def init_command(
    yes: Annotated[
        bool,
        typer.Option("--yes", help="Non-interactive: use existing env values, skip prompts."),
    ] = False,
) -> None:
    """Interactive setup wizard: credentials, connection test, taxonomy check, profile, doctor."""
    from ..init_wizard import run_init_wizard

    run_init_wizard(yes=yes)


def settle_up_command(
    month: Annotated[
        str,
        typer.Option("--month", help="Month to settle, format YYYY-MM (e.g. 2026-04)."),
    ],
    tag: Annotated[
        str,
        typer.Option("--tag", help="Tag identifying shared transactions."),
    ] = "Shared",
) -> None:
    """Sum Shared-tagged transactions by owner for a month and report who owes whom."""
    from rich.table import Table

    from ..shared_expenses import run_settle_up, settle_line

    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        console.print("[red]--month must be in YYYY-MM format (e.g. 2026-04).[/]")
        raise typer.Exit(code=1)

    try:
        result = run_settle_up(month=month, tag=tag)
    except FileNotFoundError as error:
        exit_with_file_error(error)

    table = Table(title=f"Shared Expenses — {month}")
    table.add_column("Owner")
    table.add_column("Shared total", justify="right")
    table.add_column("Count", justify="right")
    for row in result["owners"]:
        table.add_row(row["owner"], _format_amount(row["total"]), str(row["count"]))
    console.print(table)

    summary = f"Combined: {_format_amount(result['combined'])}"
    if result["fairShare"] is not None:
        summary += f"   Fair share each: {_format_amount(result['fairShare'])}"
    console.print(summary)
    console.print(f"[green]{settle_line(result)}[/]")
    for warning in result["warnings"]:
        console.print(f"[yellow]{warning}[/]")
    console.print("[dim]Written to data/shared/latest/[/]")


def init_profile_command(
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite existing profile.yaml without prompting."),
    ] = False,
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Profile path to write."),
    ] = Path("profile.yaml"),
    use_data: Annotated[
        bool,
        typer.Option(
            "--data/--no-data",
            help="Prefill from data/raw/latest and data/normalized/latest when available.",
        ),
    ] = True,
    interactive: Annotated[
        bool,
        typer.Option(
            "--interactive/--no-interactive",
            help="Prompt for people, kids, and home-upgrade assumptions (TTY only).",
        ),
    ] = True,
) -> None:
    """Generate a retirement simulator profile.yaml, prefilling from local data if available."""
    from ..profile import build_profile_yaml, infer_profile_data

    dest = output
    if dest.exists() and not force:
        confirmed = typer.confirm("profile.yaml already exists. Overwrite?")
        if not confirmed:
            raise typer.Abort()

    existing = dest if dest.exists() else None
    answers = None
    if interactive and sys.stdin.isatty():
        from ..profile_prompt import prompt_profile_answers

        data = infer_profile_data(existing_profile=existing, use_data=use_data)
        answers = prompt_profile_answers(data)

    result = build_profile_yaml(
        existing_profile=existing,
        use_data=use_data,
        answers=answers,
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(result.yaml_text, encoding="utf-8")
    console.print(f"[green]Created:[/] {dest}")
    if result.inferred_fields:
        console.print(
            "[cyan]Prefilled from local Monarch data:[/] " + ", ".join(result.inferred_fields)
        )
    else:
        console.print("[yellow]No usable local data found; wrote editable starter defaults.[/]")
    console.print("[cyan]Review it, then load it in the standalone retirement simulator.[/]")


def retire_command(
    profile_path: Annotated[
        Path | None,
        typer.Option("--profile", help="Path to profile.yaml (default: search cwd)."),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output", help="Output HTML path (default: reports/retirement/simulation.html)."
        ),
    ] = None,
    open_browser: Annotated[
        bool,
        typer.Option("--open", help="Open the generated HTML in your default browser."),
    ] = False,
) -> None:
    """Generate a personalized retirement simulation HTML from profile.yaml."""
    import webbrowser

    from ..paths import retirement_dir
    from ..profile import ProfileNotFoundError, load_profile
    from ..retire import generate_retirement_html

    try:
        profile = load_profile(profile_path)
    except ProfileNotFoundError as e:
        console.print(f"[red]{e}[/]")
        raise typer.Exit(1) from None

    out_path = output or (retirement_dir() / "simulation.html")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html = generate_retirement_html(profile)
    out_path.write_text(html)
    console.print(f"[green]Retirement simulation written:[/] {out_path}")

    if open_browser:
        webbrowser.open(f"file://{out_path.absolute()}")


def portfolio_command(
    top: Annotated[
        int,
        typer.Option("--top", help="Number of top holdings to display."),
    ] = 20,
    save: Annotated[
        bool,
        typer.Option(
            "--save",
            help="Write holdings JSON to data/normalized/latest/portfolio-holdings.json.",
        ),
    ] = False,
) -> None:
    """Fetch portfolio holdings from Monarch and display allocation summary."""
    import json
    from typing import Any, cast

    from rich.table import Table

    from ..monarch_api import fetch_portfolio_allocation
    from ..paths import normalized_latest_dir

    alloc = cast(dict[str, Any], run_async(fetch_portfolio_allocation()))
    total = float(alloc["totalValue"])
    by_type = cast(dict[str, float], alloc["byType"])
    holdings = cast(list[dict[str, Any]], alloc["holdings"])

    console.print(f"\n[bold]Portfolio: {alloc['count']} holdings, total ${total:,.0f}[/]\n")

    type_table = Table(title="By Asset Type")
    type_table.add_column("Type")
    type_table.add_column("Value", justify="right")
    type_table.add_column("%", justify="right")
    type_table.add_column("Count", justify="right")
    for t, val in sorted(by_type.items(), key=lambda x: -x[1]):
        count = sum(1 for h in holdings if (h.get("security") or {}).get("typeDisplay") == t)
        type_table.add_row(t, f"${val:>12,.0f}", f"{val / total * 100:.1f}%", str(count))
    console.print(type_table)

    top_table = Table(title=f"Top {top} Holdings")
    top_table.add_column("#", justify="right")
    top_table.add_column("Ticker")
    top_table.add_column("Name")
    top_table.add_column("Type")
    top_table.add_column("Value", justify="right")
    top_table.add_column("%", justify="right")
    for i, h in enumerate(holdings[:top], 1):
        sec = h.get("security") or {}
        val = float(h.get("totalValue") or 0)
        top_table.add_row(
            str(i),
            sec.get("ticker", "?"),
            (sec.get("name") or "?")[:40],
            sec.get("typeDisplay", "?"),
            f"${val:>12,.0f}",
            f"{val / total * 100:.2f}%",
        )
    console.print(top_table)

    if save:
        out = normalized_latest_dir() / "portfolio-holdings.json"
        out.write_text(json.dumps(alloc["holdings"], indent=2))
        console.print(f"[green]Saved:[/] {out}")
