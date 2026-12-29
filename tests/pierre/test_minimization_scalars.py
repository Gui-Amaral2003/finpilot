import logging
from decimal import Decimal

import pytest

from finpilot.adapters.pierre.minimization import (
    FIELD_RULES,
    minimize_transaction,
    minimize_transactions,
)

# Listas escritas à mão para que mudar o que entra na Bronze exija alterar o teste.
ALLOWED = """
id provider_id account_id account_item_id account_type account_subtype connector_name amount
currency_code amount_in_account_currency type status movement_type operation_type operationType
manual_transaction credit_card_data date created_at installment_due_date description
original_description category original_category categoryReviewed tr_source tr_confidence bill_id
bill_due_date bill_period_start bill_period_end official_bill_amount
""".split()
FORBIDDEN = """
account_name connector_image_url item_bank_name tr_reasoning payment_data account_credit_data
merchant
""".split()


def test_scalar_projection() -> None:
    source: dict[str, object] = {
        "id": "txn_001",
        "date": "2026-12-01",
        "amount": Decimal("-10.50"),
        "amount_in_account_currency": None,
        "official_bill_amount": 0,
        "manual_transaction": False,
        "operation_type": "A",
        "operationType": "B",
        "categoryReviewed": "yes",
        "tr_confidence": "high",
    }
    result = minimize_transaction(source.copy())
    assert result == source
    assert result["manual_transaction"] is False
    assert type(result["official_bill_amount"]) is int
    amount = result["amount"]
    assert isinstance(amount, Decimal)
    assert amount.as_tuple() == Decimal("-10.50").as_tuple()


@pytest.mark.parametrize("field", sorted(FIELD_RULES.keys() - {"credit_card_data"}))
def test_scalar_rejects_nested_data(field: str) -> None:
    with pytest.raises(ValueError, match=f"^{field}: Invalid Pierre") as error:
        minimize_transaction({field: {"document": "private_marker"}})
    assert "private_marker" not in str(error.value)


@pytest.mark.parametrize("value", [10.5, Decimal("NaN"), Decimal("Infinity"), [1]])
def test_unsafe_amount_is_rejected(value: object) -> None:
    with pytest.raises(ValueError, match="^amount: Invalid Pierre scalar value$"):
        minimize_transaction({"amount": value})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("amount", "10.50"),
        ("amount", True),
        ("manual_transaction", 0),
        ("manual_transaction", "false"),
        ("categoryReviewed", True),
        ("tr_confidence", Decimal("0.92")),
        ("id", 1),
    ],
)
def test_unexpected_scalar_type_is_left_for_silver(field: str, value: object) -> None:
    result = minimize_transaction({field: value})
    assert result == {field: value}
    assert type(result[field]) is type(value)


def test_allowed_and_forbidden_fields(caplog: pytest.LogCaptureFixture) -> None:
    assert sorted(FIELD_RULES) == sorted(ALLOWED)
    row: dict[str, object] = dict.fromkeys(FORBIDDEN, "private_marker")
    row["id"] = "txn_001"
    with caplog.at_level(logging.WARNING):
        assert minimize_transactions([row]) == [{"id": "txn_001"}]
    assert not caplog.records


def test_descriptions_and_billing_states() -> None:
    states: list[dict[str, object]] = [{}, {"bill_id": None}, {"bill_id": ""}, {"bill_id": "b"}]
    for state in states:
        row = {**state, "description": "  LOJA  24 ", "original_description": "PIX a@example.org"}
        assert minimize_transaction(row) == {
            **state,
            "description": "  LOJA  24 ",
            "original_description": "PIX [email]",
        }
        assert row["original_description"] == "PIX a@example.org"


def test_unknown_keys_are_counted_once(caplog: pytest.LogCaptureFixture) -> None:
    rows: list[dict[str, object]] = [{"new": "hidden"}, {"new": "hidden", "other": 5}]
    with caplog.at_level(logging.WARNING):
        assert minimize_transactions(rows) == [{}, {}]
    assert caplog.messages == [
        "pierre.get_transactions unknown_fields envelope=0 transaction=2 card=0"
    ]
