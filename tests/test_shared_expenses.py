from __future__ import annotations

from monarch_money_tools.shared_expenses import compute_settle_up


def _txn(**overrides):
    base = {
        "date": "2026-04-10",
        "signedAmount": -10.0,
        "merchantName": "Store",
        "categoryName": "Shopping",
        "owner": "Alex",
        "tags": ["Shared"],
        "isPending": False,
    }
    base.update(overrides)
    return base


def test_filters_and_totals_by_owner_with_refund_netting():
    transactions = [
        _txn(owner="Alex", signedAmount=-100.0),
        _txn(owner="Alex", signedAmount=20.0),  # refund nets out
        _txn(owner="Jordan", signedAmount=-50.0),
        _txn(owner="Alex", signedAmount=-999.0, tags=["coffee"]),  # not Shared
        _txn(owner="Alex", signedAmount=-999.0, date="2026-03-31"),  # other month
        _txn(owner="Alex", signedAmount=-999.0, isPending=True),  # pending
    ]

    result = compute_settle_up(transactions, month="2026-04", tag="Shared")

    owners = {row["owner"]: row for row in result["owners"]}
    assert owners["Alex"]["total"] == 80.0
    assert owners["Alex"]["count"] == 2
    assert owners["Jordan"]["total"] == 50.0
    assert result["combined"] == 130.0
    assert result["fairShare"] == 65.0
    assert len(result["lineItems"]) == 3


def test_tag_match_is_case_insensitive():
    transactions = [_txn(owner="Alex", tags=["shared"]), _txn(owner="Jordan", tags=["SHARED"])]

    result = compute_settle_up(transactions, month="2026-04", tag="Shared")

    assert {row["owner"] for row in result["owners"]} == {"Alex", "Jordan"}
    assert result["combined"] == 20.0
