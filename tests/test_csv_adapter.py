from __future__ import annotations

from pathlib import Path

from monarch_money_tools.csv_adapter import import_transactions_from_csv, slugify, split_tags
from monarch_money_tools.normalizer import normalize_accounts, normalize_transactions

FIXTURE = Path("tests/fixtures/monarch_transactions.csv")


def test_import_transactions_from_csv_extracts_reference_data() -> None:
    imported = import_transactions_from_csv(FIXTURE)

    assert len(imported.transactions) == 10
    assert imported.accounts[0]["displayName"] == "Checking"
    assert {category["name"] for category in imported.categories} >= {"Dining", "Groceries"}


def test_normalized_transactions_keep_amount_signs_and_tags() -> None:
    imported = import_transactions_from_csv(FIXTURE)
    transactions = normalize_transactions(
        imported.transactions, imported.accounts, imported.categories
    )

    coffee = transactions[0]
    payroll = transactions[-1]
    assert coffee["signedAmount"] == -5.25
    assert coffee["amount"] == 5.25
    assert coffee["tags"] == ["coffee", "work"]
    assert payroll["signedAmount"] == 2500.0


def test_normalize_accounts_preserves_api_type_and_balances() -> None:
    accounts = normalize_accounts(
        [
            {
                "id": "a1",
                "displayName": "Brokerage",
                "institution": {"name": "Example"},
                "type": {"name": "brokerage", "display": "Brokerage"},
                "subtype": {"name": "st_401k", "display": "401k"},
                "isHidden": False,
                "displayBalance": 1234.56,
                "signedBalance": 1234.56,
                "updatedAt": "2026-05-28T00:00:00Z",
                "ownedByUser": {"id": "u1", "displayName": "Nathan"},
            }
        ]
    )

    assert accounts[0]["type"] == "brokerage"
    assert accounts[0]["subtype"] == "st_401k"
    assert accounts[0]["displayBalance"] == 1234.56
    assert accounts[0]["signedBalance"] == 1234.56
    assert accounts[0]["updatedAt"] == "2026-05-28T00:00:00Z"
    assert accounts[0]["ownerName"] == "Nathan"


def test_normalize_transactions_stamps_account_owner_from_owned_by_user() -> None:
    accounts = [
        {
            "id": "a1",
            "displayName": "Nathan Checking",
            "ownedByUser": {"id": "u1", "displayName": "Nathan"},
        },
        {"id": "a2", "displayName": "Cash"},  # no ownedByUser (e.g. CSV-synthesized)
    ]
    transactions = [
        {"id": "t1", "date": "2026-04-01", "amount": 10, "accountId": "a1"},
        {"id": "t2", "date": "2026-04-02", "amount": 20, "accountId": "a2"},
    ]
    normalized = normalize_transactions(transactions, accounts, [])

    assert normalized[0]["accountOwner"] == "Nathan"
    assert normalized[1]["accountOwner"] == ""


def test_helpers() -> None:
    assert slugify("Credit Card Payment", "category") == "credit-card-payment"
    assert slugify("", "account") == "account-unknown"
    assert split_tags("a;b | c, d") == ["a", "b", "c", "d"]
