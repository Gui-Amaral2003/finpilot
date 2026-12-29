import gzip
import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from finpilot.adapters.pierre.minimization import minimize_transactions_response
from finpilot.bronze.local import (
    BronzeConflictError,
    BronzeIntegrityError,
    CollectionKey,
    store_payload,
)
from finpilot.bronze.serialization import (
    SERIALIZATION_VERSION,
    calculate_payload_hash,
    serialize_payload,
)


@pytest.fixture
def key() -> CollectionKey:
    return CollectionKey(
        "pierre", "transactions", datetime.fromisoformat("2026-12-31T23:30:00-03:00"), uuid4()
    )


def test_pierre_to_gzip(tmp_path: Path, key: CollectionKey) -> None:
    raw = json.loads(
        '{"success":true,"count":4,"data":[{"amount":10.00,"payment_data":{"name":"private"}},'
        '{"id":"b","bill_id":null},{"id":"c","bill_id":""},'
        '{"id":"d","bill_id":"bill","date":"2026-12-31","credit_card_data":{"totalAmount":150.90}}]}',
        parse_float=Decimal,
    )
    payload = minimize_transactions_response(raw)
    obj = store_payload(tmp_path, key, payload)
    assert obj.created and obj.serialization_version == SERIALIZATION_VERSION
    assert (
        obj.relative_path == Path("pierre/transactions/2027-01-01") / f"{key.collection_id}.json.gz"
    )
    compressed = (tmp_path / obj.relative_path).read_bytes()
    assert compressed[4:8] == bytes(4)
    data = gzip.decompress(compressed)
    assert data == serialize_payload(payload)
    assert obj.payload_hash == calculate_payload_hash(data)
    assert b"private" not in data
    rows = json.loads(data, parse_float=Decimal)["data"]
    assert rows[0]["amount"].as_tuple() == Decimal("10.00").as_tuple()
    assert "bill_id" not in rows[0] and "id" not in rows[0]
    assert rows[1]["bill_id"] is None
    assert rows[2]["bill_id"] == ""
    assert rows[3]["bill_id"] == "bill" and rows[3]["date"] == "2026-12-31"


def test_retry_uses_original_start(tmp_path: Path, key: CollectionKey) -> None:
    first = store_payload(tmp_path, key, {"b": 1, "a": 2})
    restored = CollectionKey(
        key.source, key.entity, key.started_at.astimezone(UTC), UUID(str(key.collection_id))
    )
    retry = store_payload(tmp_path, restored, {"a": 2, "b": 1})
    assert retry == replace(first, created=False)
    other = store_payload(tmp_path, replace(key, collection_id=uuid4()), {"b": 1, "a": 2})
    assert other.created and other.payload_hash == first.payload_hash
    assert other.relative_path != first.relative_path
    assert len(list(tmp_path.rglob("*.gz"))) == 2


def test_conflict_preserves_file(tmp_path: Path, key: CollectionKey) -> None:
    path = tmp_path / store_payload(tmp_path, key, {"x": 1}).relative_path
    original = path.read_bytes()
    with pytest.raises(BronzeConflictError):
        store_payload(tmp_path, key, {"x": 2})
    assert path.read_bytes() == original


@pytest.mark.parametrize("damage", ["empty", "invalid", "truncated", "crc"])
def test_corruption(tmp_path: Path, key: CollectionKey, damage: str) -> None:
    path = tmp_path / store_payload(tmp_path, key, {}).relative_path
    data = path.read_bytes()
    bad = {
        "empty": b"",
        "invalid": b"invalid",
        "truncated": data[:-2],
        "crc": data[:-8] + bytes([data[-8] ^ 1]) + data[-7:],
    }[damage]
    path.write_bytes(bad)
    with pytest.raises(BronzeIntegrityError):
        store_payload(tmp_path, key, {})
    assert path.read_bytes() == bad


@pytest.mark.parametrize("name", ["..", "bank/acc", "NUL", "nul", "com1", "a\\b", ""])
def test_invalid_labels(key: CollectionKey, name: str) -> None:
    with pytest.raises(ValueError):
        replace(key, entity=name)


def test_naive_start(key: CollectionKey) -> None:
    with pytest.raises(ValueError):
        replace(key, started_at=datetime(2026, 12, 31))


def test_concurrent_writes(tmp_path: Path, key: CollectionKey) -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: store_payload(tmp_path, key, {"x": 1}), range(16)))
    assert sum(obj.created for obj in results) == 1
    assert len({obj.payload_hash for obj in results}) == 1
    assert list((tmp_path / key.relative_path).parent.iterdir()) == [tmp_path / key.relative_path]


@pytest.mark.parametrize("after_link", [False, True])
def test_interrupted_publication(
    tmp_path: Path, key: CollectionKey, monkeypatch: pytest.MonkeyPatch, after_link: bool
) -> None:
    link = os.link

    def interrupt(src: Path, dst: Path) -> None:
        if after_link:
            link(src, dst)
        raise OSError("simulated interruption")

    with monkeypatch.context() as patch:
        patch.setattr(os, "link", interrupt)
        with pytest.raises(OSError, match="simulated interruption"):
            store_payload(tmp_path, key, {})
    assert not list(tmp_path.rglob("*.tmp"))
    assert (tmp_path / key.relative_path).exists() == after_link
    assert store_payload(tmp_path, key, {}).created == (not after_link)


def test_bad_temp_never_published(
    tmp_path: Path, key: CollectionKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gzip, "compress", lambda *args, **kwargs: b"broken")
    with pytest.raises(BronzeIntegrityError):
        store_payload(tmp_path, key, {})
    assert not (tmp_path / key.relative_path).exists()
    assert not list(tmp_path.rglob("*.tmp"))


@pytest.mark.parametrize("same", [True, False])
def test_competing_publisher(
    tmp_path: Path, key: CollectionKey, monkeypatch: pytest.MonkeyPatch, same: bool
) -> None:
    link = os.link
    winner = gzip.compress(b'{"x":1}' if same else b'{"x":2}', mtime=0)

    def race(src: Path, dst: Path) -> None:
        dst.write_bytes(winner)
        link(src, dst)

    monkeypatch.setattr(os, "link", race)
    if same:
        assert not store_payload(tmp_path, key, {"x": 1}).created
    else:
        with pytest.raises(BronzeConflictError):
            store_payload(tmp_path, key, {"x": 1})
    assert (tmp_path / key.relative_path).read_bytes() == winner
    assert not list(tmp_path.rglob("*.tmp"))
