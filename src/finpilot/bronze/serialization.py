"""Formato v1 da Bronze. O hash cobre os bytes JSON antes da compressão."""

from decimal import Decimal, localcontext
from hashlib import sha256

import simplejson

SERIALIZATION_VERSION = 1


def _validate(value: object, active: set[int]) -> None:
    # O encoder também aceita float, tupla e bytes. A Bronze rejeita esses tipos.
    if value is None or type(value) in (str, int, bool):
        return
    if type(value) is Decimal and value.is_finite():
        return
    if type(value) not in (dict, list):
        raise ValueError("Unsupported Bronze value")

    identity = id(value)
    if identity in active:
        raise ValueError("Circular Bronze payload")
    active.add(identity)
    if isinstance(value, dict):
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("Invalid Bronze key")
            _validate(item, active)
    elif isinstance(value, list):
        for item in value:
            _validate(item, active)
    active.remove(identity)


def serialize_payload(payload: dict[str, object]) -> bytes:
    """Serializa um objeto já minimizado, mantendo a escala decimal e a ordem das listas."""
    if type(payload) is not dict:
        raise ValueError("Expected a Bronze object")
    try:
        _validate(payload, set())
        # str(Decimal) usa o contexto ativo para escolher entre 'E' e 'e'.
        with localcontext(capitals=1):
            text = simplejson.dumps(
                payload,
                use_decimal=True,
                allow_nan=False,
                sort_keys=True,
                # Um emoji cortado na origem (surrogate isolado) não existe em UTF-8.
                ensure_ascii=True,
                separators=(",", ":"),
            )
        return text.encode("utf-8")
    except ValueError, TypeError, OverflowError, RecursionError:
        # Não propagar conteúdo da fonte em erros de codificação ou no contexto.
        pass
    raise ValueError("Invalid Bronze payload")


def calculate_payload_hash(payload_bytes: bytes) -> str:
    """Retorna o SHA-256 hexadecimal dos mesmos bytes enviados ao Gzip."""
    return sha256(payload_bytes).hexdigest()
