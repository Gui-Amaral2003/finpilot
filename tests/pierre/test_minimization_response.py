import json
import logging
from copy import deepcopy
from decimal import Decimal

import pytest

from finpilot.adapters.pierre.minimization import CountPolicy, minimize_transactions_response


@pytest.fixture
def raw_response() -> dict[str, object]:
    # Simula o corpo JSON antes da integração HTTP.
    payload: dict[str, object] = json.loads(
        """
        {
          "success": true, "count": 4, "filters": {"account": "private_marker"},
          "data": [
            {"id": "a", "amount": -12.50, "description": "PIX a@example.org",
             "payment_data": {"receiver": {"name": "private_marker"}}},
            {"id": "b", "bill_id": null, "credit_card_data": null},
            {"id": "c", "bill_id": "", "credit_card_data": {}},
            {"id": "d", "bill_id": "root", "credit_card_data": {
                "installmentNumber": 2, "totalInstallments": 10, "billId": "card"
            }}
          ]
        }
        """,
        parse_float=Decimal,
    )
    return payload


def test_full_response(raw_response: dict[str, object], caplog: pytest.LogCaptureFixture) -> None:
    original = deepcopy(raw_response)
    result = minimize_transactions_response(raw_response)
    assert result == {
        "success": True,
        "count": 4,
        "data": [
            {"id": "a", "amount": Decimal("-12.50"), "description": "PIX [email]"},
            {"id": "b", "bill_id": None, "credit_card_data": None},
            {"id": "c", "bill_id": "", "credit_card_data": {}},
            {
                "id": "d",
                "bill_id": "root",
                "credit_card_data": {
                    "installmentNumber": 2,
                    "totalInstallments": 10,
                    "billId": "card",
                },
            },
        ],
    }
    assert raw_response == original
    assert not caplog.records


def test_empty_success(caplog: pytest.LogCaptureFixture) -> None:
    payload = {"success": True, "count": 0, "data": []}
    with caplog.at_level(logging.INFO):
        assert minimize_transactions_response(payload) == payload
    assert caplog.messages == ["pierre.get_transactions empty_response"]


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        "private_marker",
        {},
        {"success": False, "error": "private_marker", "data": [], "count": 0},
        {"success": 1, "data": [], "count": 0},
        {"success": True, "count": 0},
        {"success": True, "data": {}, "count": 0},
        {"success": True, "data": [], "count": False},
        {"success": True, "data": [], "count": "0"},
        {"success": True, "data": [], "count": -1},
    ],
)
def test_invalid_response(payload: object, caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(ValueError) as error:
        minimize_transactions_response(payload)
    assert "private_marker" not in str(error.value)
    assert not caplog.records


@pytest.mark.parametrize(
    "bad",
    [
        None,
        1,
        {"id": {"secret": "private_marker"}},
        {"id": "b", "amount": ["private_marker"]},
        {"id": "b", "credit_card_data": "private_marker"},
    ],
)
def test_invalid_second_row_aborts_batch(bad: object) -> None:
    payload = {"success": True, "count": 2, "data": [{"id": "a"}, bad]}
    with pytest.raises(ValueError) as error:
        minimize_transactions_response(payload)
    assert "private_marker" not in str(error.value)


def test_one_warning_for_three_levels(caplog: pytest.LogCaptureFixture) -> None:
    payload = {
        "success": True,
        "count": 1,
        "extra": "private_marker",
        "data": [{"id": "a", "extra": 1, "credit_card_data": {"extra": 2}}],
    }
    with caplog.at_level(logging.WARNING):
        result = minimize_transactions_response(payload)
    assert caplog.messages == [
        "pierre.get_transactions unknown_fields envelope=1 transaction=1 card=1"
    ]
    assert result["data"] == [{"id": "a", "credit_card_data": {}}]


def test_preserve_repeated_ids_for_later_review() -> None:
    payload = {"success": True, "count": 2, "data": [{"id": "a"}, {"id": "a"}]}
    assert minimize_transactions_response(payload) == payload


def test_keep_583_rows_with_two_missing_ids() -> None:
    rows: list[dict[str, object]] = [{"id": f"txn_{i}", "amount": i} for i in range(583)]
    for index in (10, 582):
        del rows[index]["id"]
        rows[index]["payment_data"] = {"name": "private_marker"}
    expected = [
        {"id": f"txn_{i}", "amount": i} if i not in (10, 582) else {"amount": i} for i in range(583)
    ]
    result = minimize_transactions_response(
        {"success": True, "data": rows, "count": 583}, count_policy=CountPolicy.REQUIRED_LIST_SIZE
    )
    assert result == {"success": True, "data": expected, "count": 583}


@pytest.mark.parametrize("row", [{}, {"id": None}, {"id": ""}, {"id": "  "}])
def test_preserve_missing_and_empty_identifiers(row: dict[str, object]) -> None:
    payload = {"success": True, "data": [{"id": "a"}, row]}
    assert minimize_transactions_response(deepcopy(payload)) == payload


@pytest.mark.parametrize("fields", [{}, {"count": None}, {"count": 0}, {"count": 99}])
def test_unconfirmed_count_keeps_source(fields: dict[str, object]) -> None:
    payload = {"success": True, "data": [{"id": "a"}], **fields}
    assert minimize_transactions_response(payload) == payload


def test_only_required_count_rejects_absence() -> None:
    payload = {"success": True, "data": []}
    assert (
        minimize_transactions_response(payload, count_policy=CountPolicy.OPTIONAL_LIST_SIZE)
        == payload
    )
    with pytest.raises(ValueError, match="Missing Pierre transaction count"):
        minimize_transactions_response(payload, count_policy=CountPolicy.REQUIRED_LIST_SIZE)


@pytest.mark.parametrize("policy", [CountPolicy.OPTIONAL_LIST_SIZE, CountPolicy.REQUIRED_LIST_SIZE])
@pytest.mark.parametrize("count", [None, 0, 2])
def test_enforce_list_size_when_guaranteed(policy: CountPolicy, count: int | None) -> None:
    with pytest.raises(ValueError, match="Invalid Pierre transaction count"):
        minimize_transactions_response(
            {"success": True, "count": count, "data": [{"id": "a"}]}, count_policy=policy
        )


def test_keep_civil_date_and_timestamp_verbatim() -> None:
    row = {"date": "2026-12-31", "created_at": "2026-12-31T23:30:00-03:00"}
    assert minimize_transactions_response({"success": True, "data": [row]})["data"] == [row]


def test_invalid_envelope_does_not_keep_input_in_context() -> None:
    payload = {"success": True, "count": "private_marker", "data": []}
    with pytest.raises(ValueError, match="Invalid Pierre transactions envelope") as error:
        minimize_transactions_response(payload)
    assert error.value.__context__ is None


def test_unexpected_scalar_type_keeps_whole_batch() -> None:
    rows: list[dict[str, object]] = [{"id": f"txn_{i}"} for i in range(583)]
    rows[400] |= {"tr_confidence": Decimal("0.92"), "categoryReviewed": True, "amount": "10.50"}
    payload = {"success": True, "data": rows, "count": 583}
    assert minimize_transactions_response(payload) == payload


def test_unsafe_value_reports_position_and_field() -> None:
    card = {"billId": {"name": "private_marker"}}
    payload = {"success": True, "data": [{"id": "a"}, {"id": "b", "credit_card_data": card}]}
    with pytest.raises(ValueError) as error:
        minimize_transactions_response(payload)
    assert str(error.value) == (
        "Invalid Pierre transaction at index 1: "
        "credit_card_data: billId: Invalid Pierre scalar value"
    )


@pytest.mark.parametrize(("rows", "count"), [([], 5), ([{"id": "a"}], 0), ([{"id": "a"}], 99)])
def test_unconfirmed_count_mismatch_warns(
    rows: list[dict[str, object]], count: int, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        minimize_transactions_response({"success": True, "data": rows, "count": count})
    assert caplog.messages == [
        f"pierre.get_transactions count_mismatch declared={count} received={len(rows)}"
    ]
