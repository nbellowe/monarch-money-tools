from __future__ import annotations

from pathlib import Path
from typing import Any

from .paths import shared_latest_dir
from .storage import load_bundle, reset_dir, write_csv, write_json, write_text

JsonObject = dict[str, Any]


def compute_settle_up(transactions: list[JsonObject], month: str, tag: str) -> JsonObject:
    """Sum `tag`-tagged, non-pending transactions for `month`, grouped by account owner.

    Transactions are grouped by **account owner** (``accountOwner`` field — the
    owner of the account the transaction belongs to, stamped by the normalizer
    from ``ownedByUser.displayName``). A blank account owner (e.g. CSV imports
    without account ownership data) is bucketed under ``unknown``.

    Returns a dict with per-owner totals (positive net spend), combined spend,
    fair share, line items, and settle-up fields. ``fairShare``,
    ``settleAmount``, ``payer``, and ``payee`` are populated only when there are
    exactly two named owners; when there are fewer or more, they remain ``None``
    and a warning is added. Transactions with a blank account owner are excluded
    from the split math and bucketed under ``unknown``; if any exist they are
    surfaced in ``warnings``.
    """
    tag_lower = tag.lower()
    line_items: list[JsonObject] = []
    for transaction in transactions:
        if transaction.get("isPending"):
            continue
        if not str(transaction.get("date") or "").startswith(month):
            continue
        tags = [str(t).lower() for t in (transaction.get("tags") or [])]
        if tag_lower not in tags:
            continue
        line_items.append(
            {
                "owner": str(transaction.get("accountOwner") or "").strip(),
                "date": str(transaction.get("date") or ""),
                "merchant": str(transaction.get("merchantName") or ""),
                "category": str(transaction.get("categoryName") or ""),
                "signedAmount": float(transaction.get("signedAmount") or 0.0),
            }
        )

    totals: dict[str, float] = {}
    counts: dict[str, int] = {}
    for item in line_items:
        owner = item["owner"]
        totals[owner] = totals.get(owner, 0.0) - item["signedAmount"]
        counts[owner] = counts.get(owner, 0) + 1

    named = {owner: total for owner, total in totals.items() if owner}
    owners = [
        {"owner": owner, "total": round(named[owner], 2), "count": counts[owner]}
        for owner in sorted(named)
    ]

    unknown = {
        "total": round(totals.get("", 0.0), 2),
        "count": counts.get("", 0),
    }
    warnings: list[str] = []
    if unknown["count"]:
        warnings.append(
            f"{unknown['count']} shared transaction(s) have no owner "
            f"(${abs(unknown['total']):,.2f}); fix the owner in Monarch and re-run."
        )

    combined = round(sum(named.values()), 2)

    result: JsonObject = {
        "month": month,
        "tag": tag,
        "owners": owners,
        "unknown": unknown,
        "combined": combined,
        "fairShare": None,
        "settleAmount": None,
        "payer": None,
        "payee": None,
        "lineItems": line_items,
        "warnings": warnings,
    }

    if len(named) == 2:
        ranked = sorted(named.items(), key=lambda kv: kv[1])  # ascending by total
        (low_owner, low_amount), (high_owner, high_amount) = ranked
        settle = round((high_amount - low_amount) / 2, 2)
        result["fairShare"] = round(combined / 2, 2)
        result["settleAmount"] = settle
        if settle > 0:
            result["payer"] = low_owner
            result["payee"] = high_owner
    else:
        warnings.append(
            f"Settle-up needs exactly two owners; found {len(named)}. "
            "Reporting per-owner totals only."
        )

    return result


def run_settle_up(month: str, tag: str = "Shared") -> JsonObject:
    bundle = load_bundle()
    transactions = bundle.get("transactions") or []
    result = compute_settle_up(transactions, month=month, tag=tag)

    out_dir = shared_latest_dir()
    reset_dir(out_dir)
    write_json(out_dir / "settle-up.json", result)
    write_csv(out_dir / "report.csv", result["lineItems"])
    _write_markdown(out_dir / "report.md", result)
    return result


def settle_line(result: JsonObject) -> str:
    """One-line human summary of who owes whom (or that things are even)."""
    settle = result["settleAmount"]
    if settle is None:
        return f"No settle-up for {result['month']} (need exactly two owners)."
    if settle == 0:
        return f"Even for {result['month']} — nothing owed."
    return f"{result['payer']} owes {result['payee']} ${settle:,.2f} for {result['month']}."


def _money(amount: float) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}"


def _md(value: str) -> str:
    return str(value).replace("|", "\\|")


def _write_markdown(path: Path, result: JsonObject) -> None:
    lines = [
        f"# Shared Expenses — {result['month']}\n\n",
        f"Tag: `{result['tag']}`\n\n",
        "| Owner | Shared total | Count |\n|---|---:|---:|\n",
    ]
    for row in result["owners"]:
        lines.append(f"| {_md(row['owner'])} | {_money(row['total'])} | {row['count']} |\n")
    lines.append(f"\n**Combined:** {_money(result['combined'])}  \n")
    if result["fairShare"] is not None:
        lines.append(f"**Fair share each:** {_money(result['fairShare'])}  \n")
    lines.append(f"\n**{settle_line(result)}**\n")
    if result["warnings"]:
        lines.append("\n## Warnings\n\n")
        for warning in result["warnings"]:
            lines.append(f"- {warning}\n")
    lines.append("\n## Line items\n\n")
    lines.append("| Owner | Date | Merchant | Category | Amount |\n|---|---|---|---|---:|\n")
    for item in result["lineItems"]:
        lines.append(
            f"| {_md(item['owner'])} | {item['date']} | {_md(item['merchant'])} "
            f"| {_md(item['category'])} | {_money(item['signedAmount'])} |\n"
        )
    write_text(path, "".join(lines))
