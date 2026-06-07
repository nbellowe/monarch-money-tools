from __future__ import annotations

from pathlib import Path

import pytest

from monarch_money_tools.shared_expenses import compute_settle_up, run_settle_up


def _txn(**overrides):
    base = {
        "date": "2026-04-10",
        "signedAmount": -10.0,
        "merchantName": "Store",
        "categoryName": "Shopping",
        "accountOwner": "Alex",
        "owner": "Shared",
        "isPending": False,
    }
    base.update(overrides)
    return base


def test_filters_and_totals_by_owner_with_refund_netting():
    transactions = [
        _txn(accountOwner="Alex", signedAmount=-100.0),
        _txn(accountOwner="Alex", signedAmount=20.0),  # refund nets out
        _txn(accountOwner="Jordan", signedAmount=-50.0),
        _txn(accountOwner="Alex", signedAmount=-999.0, owner="Alex"),  # personal, not Shared
        _txn(accountOwner="Alex", signedAmount=-999.0, date="2026-03-31"),  # other month
        _txn(accountOwner="Alex", signedAmount=-999.0, isPending=True),  # pending
    ]

    result = compute_settle_up(transactions, month="2026-04", shared_owner="Shared")

    owners = {row["owner"]: row for row in result["owners"]}
    assert owners["Alex"]["total"] == 80.0
    assert owners["Alex"]["count"] == 2
    assert owners["Jordan"]["total"] == 50.0
    assert result["combined"] == 130.0
    assert result["fairShare"] == 65.0
    assert len(result["lineItems"]) == 3


def test_owner_match_is_case_insensitive():
    transactions = [
        _txn(accountOwner="Alex", owner="shared"),
        _txn(accountOwner="Jordan", owner="SHARED"),
    ]

    result = compute_settle_up(transactions, month="2026-04", shared_owner="Shared")

    assert {row["owner"] for row in result["owners"]} == {"Alex", "Jordan"}
    assert result["combined"] == 20.0


def test_settle_amount_and_direction_for_two_owners():
    transactions = [
        _txn(accountOwner="Alex", signedAmount=-150.0),
        _txn(accountOwner="Jordan", signedAmount=-50.0),
    ]

    result = compute_settle_up(transactions, month="2026-04", shared_owner="Shared")

    # combined 200, fair share 100, Alex paid 150 so Jordan owes Alex 50.
    assert result["fairShare"] == 100.0
    assert result["settleAmount"] == 50.0
    assert result["payer"] == "Jordan"
    assert result["payee"] == "Alex"
    assert result["warnings"] == []
    assert result["unknown"] == {"total": 0.0, "count": 0}


def test_equal_spend_settles_to_zero():
    transactions = [
        _txn(accountOwner="Alex", signedAmount=-75.0),
        _txn(accountOwner="Jordan", signedAmount=-75.0),
    ]

    result = compute_settle_up(transactions, month="2026-04", shared_owner="Shared")

    assert result["settleAmount"] == 0.0
    assert result["payer"] is None
    assert result["payee"] is None


def test_blank_account_owner_is_bucketed_unknown_and_excluded_from_math():
    transactions = [
        _txn(accountOwner="Alex", signedAmount=-100.0),
        _txn(accountOwner="Jordan", signedAmount=-100.0),
        _txn(accountOwner="", signedAmount=-40.0),  # shared, but account has no owner
    ]

    result = compute_settle_up(transactions, month="2026-04", shared_owner="Shared")

    # Two named owners with equal spend still settle to zero; unknown is excluded.
    assert result["settleAmount"] == 0.0
    assert result["unknown"]["total"] == 40.0
    assert result["unknown"]["count"] == 1
    assert any("owner" in w.lower() for w in result["warnings"])
    assert {row["owner"] for row in result["owners"]} == {"Alex", "Jordan"}


def test_more_than_two_owners_reports_totals_but_no_settle():
    transactions = [
        _txn(accountOwner="Alex", signedAmount=-30.0),
        _txn(accountOwner="Jordan", signedAmount=-30.0),
        _txn(accountOwner="Sam", signedAmount=-30.0),
    ]

    result = compute_settle_up(transactions, month="2026-04", shared_owner="Shared")

    assert len(result["owners"]) == 3
    assert result["settleAmount"] is None
    assert result["payer"] is None
    assert result["payee"] is None
    assert result["fairShare"] is None
    assert any("exactly two" in w.lower() for w in result["warnings"])


def test_no_shared_transactions_warns():
    result = compute_settle_up([], month="2026-04", shared_owner="Shared")

    assert result["owners"] == []
    assert result["combined"] == 0.0
    assert result["unknown"] == {"total": 0.0, "count": 0}
    assert result["lineItems"] == []
    assert result["fairShare"] is None
    assert result["settleAmount"] is None
    assert any("exactly two" in w.lower() for w in result["warnings"])


def test_run_settle_up_writes_outputs(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from monarch_money_tools.storage import write_json

    bundle = {
        "transactions": [
            _txn(accountOwner="Alex", signedAmount=-150.0),
            _txn(accountOwner="Jordan", signedAmount=-50.0),
        ]
    }
    write_json(tmp_path / "data/normalized/latest/bundle.json", bundle)

    result = run_settle_up(month="2026-04")

    assert result["settleAmount"] == 50.0
    out = tmp_path / "data/shared/latest"
    assert (out / "settle-up.json").exists()
    assert (out / "report.csv").exists()
    report_md = (out / "report.md").read_text(encoding="utf-8")
    assert "Jordan owes Alex" in report_md


def test_run_settle_up_without_bundle_raises(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(FileNotFoundError, match="normalized bundle"):
        run_settle_up(month="2026-04")


def test_markdown_money_formatting_conventional(tmp_path: Path, monkeypatch):
    """Negative amounts render as -$150.00, not $-150.00."""
    monkeypatch.chdir(tmp_path)
    from monarch_money_tools.storage import write_json

    bundle = {
        "transactions": [
            _txn(accountOwner="Alex", signedAmount=-150.0),
            _txn(accountOwner="Jordan", signedAmount=20.0),  # refund
        ]
    }
    write_json(tmp_path / "data/normalized/latest/bundle.json", bundle)

    run_settle_up(month="2026-04")

    report_md = (tmp_path / "data/shared/latest/report.md").read_text(encoding="utf-8")
    assert "-$150.00" in report_md
    assert "$20.00" in report_md
    assert "$-150.00" not in report_md


def test_line_items_include_full_transaction_detail():
    """Each line item carries enough context to feed into an AI for review."""
    transactions = [
        _txn(
            id="tx-1",
            accountOwner="Alex",
            accountName="Alex-Checking",
            merchantName="Whole Foods",
            originalMerchantName="WHOLEFDS #123",
            categoryName="Groceries",
            groupName="Food & Dining",
            notes="weekly shop",
            signedAmount=-80.0,
        ),
    ]

    result = compute_settle_up(transactions, month="2026-04", shared_owner="Shared")

    item = result["lineItems"][0]
    assert item["id"] == "tx-1"
    assert item["account"] == "Alex-Checking"
    assert item["merchant"] == "Whole Foods"
    assert item["originalMerchant"] == "WHOLEFDS #123"
    assert item["category"] == "Groceries"
    assert item["group"] == "Food & Dining"
    assert item["notes"] == "weekly shop"
    assert item["signedAmount"] == -80.0


def test_markdown_line_items_include_account_group_and_notes(tmp_path: Path, monkeypatch):
    """The Markdown report exposes account, group, and notes for each transaction."""
    monkeypatch.chdir(tmp_path)
    from monarch_money_tools.storage import write_json

    bundle = {
        "transactions": [
            _txn(
                accountOwner="Alex",
                accountName="Alex-Checking",
                merchantName="Whole Foods",
                categoryName="Groceries",
                groupName="Food & Dining",
                notes="weekly shop",
                signedAmount=-150.0,
            ),
            _txn(accountOwner="Jordan", signedAmount=-50.0),
        ]
    }
    write_json(tmp_path / "data/normalized/latest/bundle.json", bundle)

    run_settle_up(month="2026-04")

    report_md = (tmp_path / "data/shared/latest/report.md").read_text(encoding="utf-8")
    assert "Account" in report_md
    assert "Group" in report_md
    assert "Notes" in report_md
    assert "Alex-Checking" in report_md
    assert "Food & Dining" in report_md
    assert "weekly shop" in report_md


def test_non_default_shared_owner_filters_correctly():
    """Only transactions whose owner matches the specified value are included."""
    transactions = [
        _txn(accountOwner="Alex", owner="Household"),
        _txn(accountOwner="Jordan", owner="Household"),
        _txn(accountOwner="Alex", owner="Shared"),  # excluded when shared_owner="Household"
    ]

    result = compute_settle_up(transactions, month="2026-04", shared_owner="Household")

    assert {row["owner"] for row in result["owners"]} == {"Alex", "Jordan"}
    assert result["settleAmount"] is not None
    assert len(result["lineItems"]) == 2
