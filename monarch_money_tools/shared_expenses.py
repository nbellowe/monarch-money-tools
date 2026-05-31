from __future__ import annotations

from typing import Any

JsonObject = dict[str, Any]


def compute_settle_up(transactions: list[JsonObject], month: str, tag: str) -> JsonObject:
    """Sum `tag`-tagged, non-pending transactions for `month`, grouped by owner.

    Returns a dict with per-owner totals (positive net spend), combined spend,
    fair share, line items, and settle-up fields. ``settleAmount``/``payer``/
    ``payee`` are populated when there are exactly two named owners; otherwise
    they remain ``None``. Transactions with a blank owner are excluded from the
    split math and bucketed under ``unknown``; if any exist they are surfaced in
    ``warnings``.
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
                "owner": str(transaction.get("owner") or "").strip(),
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
    combined = round(sum(named.values()), 2)

    warnings: list[str] = []
    unknown = {
        "total": round(totals.get("", 0.0), 2),
        "count": counts.get("", 0),
    }
    if unknown["count"]:
        warnings.append(
            f"{unknown['count']} shared transaction(s) have no owner "
            f"(${unknown['total']:,.2f}); fix the owner in Monarch and re-run."
        )

    result: JsonObject = {
        "month": month,
        "tag": tag,
        "owners": owners,
        "unknown": unknown,
        "combined": combined,
        "fairShare": round(combined / 2, 2),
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
        result["settleAmount"] = settle
        if settle > 0:
            result["payer"] = low_owner
            result["payee"] = high_owner

    return result
