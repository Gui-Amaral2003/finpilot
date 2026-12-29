import logging

import pytest

from finpilot.adapters.pierre.minimization import (
    minimize_transaction,
    minimize_transactions,
    sanitize_description,
)


@pytest.mark.parametrize(
    "billing_data",
    [
        {},
        {"bill_id": None},
        {"bill_id": ""},
        {"bill_id": "bill_001"},
    ],
)
def test_minimize_transaction_preserves_billing_state(
    billing_data: dict[str, object],
) -> None:
    transaction = {
        "id": "txn_001",
        "payment_data": {
            "receiver": {
                "name": "Pessoa Fictícia",
                "document": "DOCUMENTO_FICTICIO",
            }
        },
        "unknown_field": "unexpected_value",
        **billing_data,
    }

    result = minimize_transaction(transaction)

    assert result == {
        "id": "txn_001",
        **billing_data,
    }


def test_known_excluded_fields_do_not_trigger_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    transactions: list[dict[str, object]] = [
        {
            "id": "txn_001",
            "payment_data": {
                "document": "DOCUMENTO_FICTICIO",
            },
        }
    ]

    with caplog.at_level(logging.WARNING):
        result = minimize_transactions(transactions)

    assert result == [{"id": "txn_001"}]
    assert not caplog.records


def test_unknown_fields_trigger_single_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    transactions: list[dict[str, object]] = [
        {
            "id": "txn_001",
            "new_field": "sensitive_value_1",
        },
        {
            "id": "txn_002",
            "new_field": "sensitive_value_2",
        },
    ]

    with caplog.at_level(logging.WARNING):
        result = minimize_transactions(transactions)

    assert result == [
        {"id": "txn_001"},
        {"id": "txn_002"},
    ]

    assert len(caplog.records) == 1
    assert caplog.messages == [
        "pierre.get_transactions unknown_fields envelope=0 transaction=1 card=0"
    ]
    assert "sensitive_value" not in caplog.text
    assert "new_field" not in caplog.text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("", ""),
        ("AMAZON MARKETPLACE", "AMAZON MARKETPLACE"),
        ("  SMART   FIT  ", "  SMART   FIT  "),
        ("LOJA\n24", "LOJA\n24"),
        ("PARCELA 03/12", "PARCELA 03/12"),
        ("PIX JOAO EXEMPLO", "PIX JOAO EXEMPLO"),
        ("PIX 000.000.000-00", "PIX [number]"),
        ("CNPJ 00.000.000/0000-00", "CNPJ [number]"),
        ("TEL (11) 90000-0000", "TEL [number]"),
        ("PIX ana@example.org", "PIX [email]"),
        ("DOC 000\t000\n00000", "DOC [number]"),
        ("PIX ***.000.000-** JOAO", "PIX [number] JOAO"),
        ("PIX •••.000.000-•• JOAO", "PIX [number] JOAO"),
        ("PIX XXX.000.000-XX JOAO", "PIX [number] JOAO"),
        ("PIX a1b2c3d4-e5f6-4a7b-8c9d-abcdefabcdef", "PIX [key]"),
        ("PEDIDO 1234567", "PEDIDO 1234567"),
        ("PEDIDO 12345678", "PEDIDO [number]"),
    ],
)
def test_sanitize_description(
    value: object,
    expected: str | None,
) -> None:
    assert sanitize_description(value) == expected


def test_minimize_transaction_sanitizes_both_descriptions() -> None:
    transaction: dict[str, object] = {
        "id": "txn_001",
        "description": "PIX JOAO EXEMPLO",
        "original_description": "PIX JOAO EXEMPLO 000.000.000-00",
    }

    result = minimize_transaction(transaction)

    assert result == {
        "id": "txn_001",
        "description": "PIX JOAO EXEMPLO",
        "original_description": "PIX JOAO EXEMPLO [number]",
    }


def test_sanitize_description_rejects_invalid_type() -> None:
    with pytest.raises(ValueError, match="Invalid Pierre description type"):
        sanitize_description({"document": "sensitive_value"})
