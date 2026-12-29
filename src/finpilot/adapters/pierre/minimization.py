import logging
import re
from collections.abc import Callable, Mapping
from decimal import Decimal
from enum import Enum
from types import MappingProxyType

from pydantic import BaseModel, ConfigDict, Field, ValidationError

logger = logging.getLogger(__name__)

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+")
_RANDOM_KEY = re.compile(r"\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b")
_MASKED_CPF = re.compile(r"[*•xX]{3}\.?\d{3}\.?\d{3}-?[*•xX]{2}")
_NUMBER = re.compile(r"\+?\(?\d(?:[\s.()/+-]*\d){7,}")


def keep_scalar(value: object) -> object:
    """Preserva valores simples. A conferência de tipos cabe à Silver (ADR-010.5.1)."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    # float indica JSON lido sem parse_float=Decimal, com perda de precisão.
    if isinstance(value, Decimal) and value.is_finite():
        return value
    raise ValueError("Invalid Pierre scalar value")


def sanitize_description(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Invalid Pierre description type")

    text = _EMAIL.sub("[email]", value)
    text = _RANDOM_KEY.sub("[key]", text)
    text = _MASKED_CPF.sub("[number]", text)
    return _NUMBER.sub("[number]", text)


def _apply_rules(
    source: Mapping[str, object], rules: Mapping[str, Callable[[object], object]]
) -> dict[str, object]:
    result: dict[str, object] = {}
    for field, value in source.items():
        if field not in rules:
            continue
        try:
            result[field] = rules[field](value)
        except ValueError as error:
            raise ValueError(f"{field}: {error}") from None
    return result


CARD_RULES: Mapping[str, Callable[[object], object]] = MappingProxyType(
    {
        "purchaseDate": keep_scalar,
        "installmentNumber": keep_scalar,
        "totalInstallments": keep_scalar,
        "totalAmount": keep_scalar,
        "billId": keep_scalar,
        "billForecastDate": keep_scalar,
        "payeeMCC": keep_scalar,
        "isFullInstallmentTransaction": keep_scalar,
        "isIndividualInstallment": keep_scalar,
    }
)


def minimize_credit_card_data(value: object) -> dict[str, object] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError("Invalid Pierre credit_card_data type")
    return _apply_rules(value, CARD_RULES)


FIELD_RULES: Mapping[str, Callable[[object], object]] = MappingProxyType(
    {
        "id": keep_scalar,
        "provider_id": keep_scalar,
        "account_id": keep_scalar,
        "account_item_id": keep_scalar,
        "account_type": keep_scalar,
        "account_subtype": keep_scalar,
        "connector_name": keep_scalar,
        "amount": keep_scalar,
        "currency_code": keep_scalar,
        "amount_in_account_currency": keep_scalar,
        "type": keep_scalar,
        "status": keep_scalar,
        "movement_type": keep_scalar,
        "operation_type": keep_scalar,
        "operationType": keep_scalar,
        "manual_transaction": keep_scalar,
        "credit_card_data": minimize_credit_card_data,
        "date": keep_scalar,
        "created_at": keep_scalar,
        "installment_due_date": keep_scalar,
        "description": sanitize_description,
        "original_description": sanitize_description,
        "category": keep_scalar,
        "original_category": keep_scalar,
        "categoryReviewed": keep_scalar,
        "tr_source": keep_scalar,
        "tr_confidence": keep_scalar,
        "bill_id": keep_scalar,
        "bill_due_date": keep_scalar,
        "bill_period_start": keep_scalar,
        "bill_period_end": keep_scalar,
        "official_bill_amount": keep_scalar,
    }
)

EXCLUDED_FIELDS = frozenset(
    {
        "account_name",
        "connector_image_url",
        "item_bank_name",
        "tr_reasoning",
        "payment_data",
        "account_credit_data",
        "merchant",
    }
)
KNOWN_FIELDS = frozenset(FIELD_RULES) | EXCLUDED_FIELDS


def minimize_transaction(transaction: dict[str, object]) -> dict[str, object]:
    return _apply_rules(transaction, FIELD_RULES)


def minimize_transactions(
    transactions: list[dict[str, object]],
    *,
    unknown_envelope_count: int = 0,
) -> list[dict[str, object]]:
    unknown: set[str] = set()
    unknown_card: set[str] = set()
    result = []

    for index, transaction in enumerate(transactions):
        unknown.update(transaction.keys() - KNOWN_FIELDS)
        try:
            result.append(minimize_transaction(transaction))
        except ValueError as error:
            raise ValueError(f"Invalid Pierre transaction at index {index}: {error}") from None
        card = transaction.get("credit_card_data")
        if isinstance(card, dict):
            unknown_card.update(card.keys() - CARD_RULES.keys())

    # O mesmo nome em níveis diferentes representa dois campos distintos.
    if unknown_envelope_count or unknown or unknown_card:
        logger.warning(
            "pierre.get_transactions unknown_fields envelope=%d transaction=%d card=%d",
            unknown_envelope_count,
            len(unknown),
            len(unknown_card),
        )

    return result


_KNOWN_ENVELOPE_FIELDS = frozenset({"success", "count", "data", "filters"})


class CountPolicy(Enum):
    """Garantias do endpoint sobre a contagem retornada."""

    UNCONFIRMED = "unconfirmed"
    OPTIONAL_LIST_SIZE = "optional_list_size"
    REQUIRED_LIST_SIZE = "required_list_size"


class _TransactionsEnvelope(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore", hide_input_in_errors=True)

    success: bool
    data: list[dict[str, object]]
    count: int | None = Field(default=None, ge=0)


def minimize_transactions_response(
    payload: object, *, count_policy: CountPolicy = CountPolicy.UNCONFIRMED
) -> dict[str, object]:
    """Valida o envelope raw e preserva a ordem dos registros para a Silver."""
    if not isinstance(count_policy, CountPolicy):
        raise ValueError("Invalid Pierre count policy")
    if not isinstance(payload, dict) or not all(isinstance(k, str) for k in payload):
        raise ValueError("Invalid Pierre response shape")
    envelope: _TransactionsEnvelope | None = None
    try:
        envelope = _TransactionsEnvelope.model_validate(payload)
    except ValidationError:
        # Lançar fora do except evita levar a entrada recebida em __context__.
        pass
    if envelope is None:
        raise ValueError("Invalid Pierre transactions envelope")

    if not envelope.success:
        raise ValueError("Pierre response did not confirm success")

    has_count = "count" in envelope.model_fields_set
    if not has_count and count_policy is CountPolicy.REQUIRED_LIST_SIZE:
        raise ValueError("Missing Pierre transaction count")
    if has_count and envelope.count != len(envelope.data):
        if count_policy is not CountPolicy.UNCONFIRMED:
            raise ValueError("Invalid Pierre transaction count")
        if envelope.count is not None:
            logger.warning(
                "pierre.get_transactions count_mismatch declared=%d received=%d",
                envelope.count,
                len(envelope.data),
            )

    # A obrigatoriedade do ID é avaliada na Silver, sem reordenar o lote.
    minimized = minimize_transactions(
        envelope.data, unknown_envelope_count=len(payload.keys() - _KNOWN_ENVELOPE_FIELDS)
    )
    result: dict[str, object] = {"success": True, "data": minimized}
    if has_count:
        result["count"] = envelope.count
    if not minimized and envelope.count in (0, None):
        logger.info("pierre.get_transactions empty_response")
    return result
