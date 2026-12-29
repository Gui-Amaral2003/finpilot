"""Armazenamento Bronze em diretório local privado com suporte a links físicos."""

import gzip
import os
import re
import zlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from finpilot.bronze.serialization import (
    SERIALIZATION_VERSION,
    calculate_payload_hash,
    serialize_payload,
)


class BronzeConflictError(Exception):
    """O conteúdo do destino não corresponde ao da coleta."""


class BronzeIntegrityError(Exception):
    """O objeto local não é um Gzip íntegro ou não é um arquivo regular."""


@dataclass(frozen=True)
class CollectionKey:
    """Reutilizar todos os campos originais em cada tentativa da mesma coleta."""

    source: str
    entity: str
    started_at: datetime
    collection_id: UUID

    def __post_init__(self) -> None:
        for label in (self.source, self.entity):
            if not re.fullmatch(r"[a-z][a-z0-9_]*", label) or re.fullmatch(
                r"con|prn|aux|nul|(?:com|lpt)[0-9]", label
            ):
                raise ValueError("Invalid Bronze path component")
        if self.started_at.utcoffset() is None:
            raise ValueError("Collection start requires a timezone")
        if not isinstance(self.collection_id, UUID):
            raise ValueError("Expected a collection UUID")

    @property
    def relative_path(self) -> Path:
        day = self.started_at.astimezone(UTC).date().isoformat()
        return Path(self.source, self.entity, day, f"{self.collection_id}.json.gz")


@dataclass(frozen=True)
class BronzeObject:
    relative_path: Path
    payload_hash: str
    created: bool
    serialization_version: int = SERIALIZATION_VERSION


def _verify(path: Path, expected_size: int, digest: str) -> None:
    if path.is_symlink() or not path.is_file():
        raise BronzeIntegrityError("Invalid Bronze file")
    try:
        # Ler até o fim valida o CRC. Limitar a expansão em caso de conflito.
        with gzip.open(path, "rb") as stream:
            data = stream.read(expected_size + 1)
    except gzip.BadGzipFile, EOFError, zlib.error:
        pass
    else:
        if not data:
            raise BronzeIntegrityError("Empty Bronze file")
        if len(data) != expected_size or calculate_payload_hash(data) != digest:
            raise BronzeConflictError("Bronze payload mismatch")
        return
    raise BronzeIntegrityError("Invalid Bronze gzip stream")


def store_payload(root: Path, key: CollectionKey, payload: dict[str, object]) -> BronzeObject:
    """Publica um payload já minimizado. Nunca substitui o arquivo de destino."""
    data = serialize_payload(payload)
    digest = calculate_payload_hash(data)
    relative = key.relative_path
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        _verify(target, len(data), digest)
        return BronzeObject(relative, digest, created=False)

    temp: Path | None = None
    try:
        with NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(gzip.compress(data, mtime=0))
            stream.flush()
            os.fsync(stream.fileno())
        _verify(temp, len(data), digest)
        try:
            # Publicação sem sobrescrita, mesmo se outro processo venceu a corrida.
            os.link(temp, target)
        except FileExistsError:
            _verify(target, len(data), digest)
            return BronzeObject(relative, digest, created=False)
        return BronzeObject(relative, digest, created=True)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
