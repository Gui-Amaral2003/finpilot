import logging
from decimal import Decimal

import pytest

from finpilot.adapters.pierre.minimization import (
    CARD_RULES,
    minimize_credit_card_data,
    minimize_transaction,
    minimize_transactions,
)


@pytest.mark.parametrize(
    "row",
    [
        {},
        {"credit_card_data": None},
        {"credit_card_data": {}},
        {"credit_card_data": {"installmentNumber": 2, "totalInstallments": 10}},
        {"credit_card_data": {"billId": None, "billForecastDate": ""}},
    ],
)
def test_card_states(row: dict[str, object]) -> None:
    assert minimize_transaction(row) == row


def test_all_card_fields_preserved_without_mutation() -> None:
    card: dict[str, object] = {
        "purchaseDate": "2026-11-12",
        "installmentNumber": 2,
        "totalInstallments": 10,
        "totalAmount": Decimal("150.90"),
        "billId": "card_bill",
        "billForecastDate": "2027-01-03",
        "payeeMCC": "0742",
        "isFullInstallmentTransaction": False,
        "isIndividualInstallment": True,
    }
    assert card.keys() == CARD_RULES.keys()
    original = card.copy()
    row: dict[str, object] = {"bill_id": "root_bill", "credit_card_data": card}
    result = minimize_transaction(row)
    assert result == {"bill_id": "root_bill", "credit_card_data": original}
    assert result["credit_card_data"] is not card
    assert card == original


@pytest.mark.parametrize("value", [[], False, 0, "private_marker", {1: "private_marker"}])
def test_invalid_card_shape(value: object) -> None:
    with pytest.raises(ValueError, match="^Invalid Pierre credit_card_data type$"):
        minimize_credit_card_data(value)


@pytest.mark.parametrize("field", sorted(CARD_RULES))
def test_card_field_rejects_nested_object(field: str) -> None:
    with pytest.raises(ValueError, match=f"^{field}: Invalid Pierre") as error:
        minimize_credit_card_data({field: {"name": "private_marker"}})
    assert "private_marker" not in str(error.value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("totalAmount", True),
        ("installmentNumber", True),
        ("totalInstallments", "10"),
        ("payeeMCC", False),
        ("isIndividualInstallment", 1),
        ("isFullInstallmentTransaction", "false"),
        ("installmentNumber", Decimal("2.0")),
    ],
)
def test_unexpected_card_scalar_is_left_for_silver(field: str, value: object) -> None:
    result = minimize_credit_card_data({field: value})
    assert result is not None
    assert result == {field: value}
    assert type(result[field]) is type(value)


def test_card_mcc_integer() -> None:
    assert minimize_credit_card_data({"payeeMCC": 1234}) == {"payeeMCC": 1234}


def test_unknown_card_only(caplog: pytest.LogCaptureFixture) -> None:
    rows: list[dict[str, object]] = [{"credit_card_data": {"new": "private_marker"}}]
    with caplog.at_level(logging.WARNING):
        assert minimize_transactions(rows) == [{"credit_card_data": {}}]
    assert caplog.messages == [
        "pierre.get_transactions unknown_fields envelope=0 transaction=0 card=1"
    ]
    assert rows[0]["credit_card_data"] == {"new": "private_marker"}


def test_unknowns_counted_by_level_once_per_batch(caplog: pytest.LogCaptureFixture) -> None:
    rows: list[dict[str, object]] = [
        {"new": 1, "credit_card_data": {"new": "private_marker", "billId": "b"}},
        {"credit_card_data": {"new": "private_marker"}},
    ]
    with caplog.at_level(logging.WARNING):
        assert minimize_transactions(rows) == [
            {"credit_card_data": {"billId": "b"}},
            {"credit_card_data": {}},
        ]
    assert caplog.messages == [
        "pierre.get_transactions unknown_fields envelope=0 transaction=1 card=1"
    ]
