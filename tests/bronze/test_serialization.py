import json
from decimal import Decimal, localcontext

import pytest

from finpilot.adapters.pierre.minimization import minimize_transactions_response
from finpilot.bronze.serialization import (
    SERIALIZATION_VERSION,
    calculate_payload_hash,
    serialize_payload,
)


def test_v1_reference_bytes_and_digest() -> None:
    encoded = serialize_payload({"amount": Decimal("10.00")})
    assert SERIALIZATION_VERSION == 1
    assert encoded == b'{"amount":10.00}'
    assert calculate_payload_hash(encoded) == (
        "7072286baaae0c970d34b86142aa2227119e63b8121c5fb3e7e8bb0c21cebee0"
    )


def test_recursive_order_ascii_and_spaces() -> None:
    first = serialize_payload({"z": [{"b": " São  Paulo ", "a": True}], "a": None})
    second = serialize_payload({"a": None, "z": [{"a": True, "b": " São  Paulo "}]})
    assert first == second == rb'{"a":null,"z":[{"a":true,"b":" S\u00e3o  Paulo "}]}'


def test_order_and_multiplicity() -> None:
    rows = [[1, 2], [2, 1], [1, 2, 2]]
    assert len({calculate_payload_hash(serialize_payload({"data": r})) for r in rows}) == 3


def test_scale_types_and_presence_are_distinct() -> None:
    values = [None, "", 10, Decimal("10.0"), Decimal("10.00"), "10.00", False, 0]
    encodings = {serialize_payload({"x": value}) for value in values}
    assert len(encodings) == len(values)
    assert serialize_payload({}) not in encodings


@pytest.mark.parametrize("literal", ["-0.00", "12345678901234567890123456789.00100", "1.2300E-20"])
def test_decimal_roundtrip(literal: str) -> None:
    value = Decimal(literal)
    with localcontext(prec=3, capitals=0):
        encoded = serialize_payload({"v": value})
    assert encoded == ('{"v":' + literal + "}").encode()
    assert json.loads(encoded, parse_float=Decimal)["v"].as_tuple() == value.as_tuple()


@pytest.mark.parametrize(
    "bad",
    [
        1.5,
        float("nan"),
        float("inf"),
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("-Infinity"),
        (1, 2),
        b"bytes",
        {1: "x"},
        {"x"},
    ],
)
def test_reject_unsupported_values_without_leaking_input(bad: object) -> None:
    with pytest.raises(ValueError, match="^Invalid Bronze payload$") as exc:
        serialize_payload({"data": [{"amount": bad}]})
    assert exc.value.__context__ is None


def test_truncated_emoji_keeps_batch() -> None:
    source = (
        rb'{"data":[{"description":"PIX \ud83d","id":"a"},'
        rb'{"description":"S\u00e3o \ud83d\ude00","id":"b"}],"success":true}'
    )
    minimized = minimize_transactions_response(json.loads(source))
    encoded = serialize_payload(minimized)
    assert encoded == source
    assert json.loads(encoded) == minimized


def test_cycle_and_shared_reference() -> None:
    row: dict[str, object] = {"a": 1}
    assert serialize_payload({"rows": [row, row]}) == b'{"rows":[{"a":1},{"a":1}]}'
    row["self"] = row
    with pytest.raises(ValueError):
        serialize_payload(row)


def test_pierre_minimized_response() -> None:
    payload = json.loads(
        '{"success":true,"count":2,"data":[{"amount":10.00,"payment_data":{"x":"private"}},'
        '{"id":"b","credit_card_data":{"totalAmount":150.90},"bill_id":null}]}',
        parse_float=Decimal,
    )
    minimized = minimize_transactions_response(payload)
    encoded = serialize_payload(minimized)
    assert encoded == (
        b'{"count":2,"data":[{"amount":10.00},{"bill_id":null,'
        b'"credit_card_data":{"totalAmount":150.90},"id":"b"}],"success":true}'
    )
    assert serialize_payload(json.loads(encoded, parse_float=Decimal)) == encoded
