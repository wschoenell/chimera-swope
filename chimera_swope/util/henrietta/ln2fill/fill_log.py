from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FillRecord:
    started_at: str
    ended_at: str
    duration_s: float
    operator: str
    stop_reason: str


class FillLog:
    def __init__(self, path: Path) -> None:
        self._path = Path(path).expanduser()

    def append(self, record: FillRecord) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        records = self._read()
        records.append(asdict(record))
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(records, indent=2))
        tmp.replace(self._path)

    def latest(self) -> FillRecord | None:
        records = self._read()
        if not records:
            return None
        return FillRecord(**records[-1])

    def _read(self) -> list[dict]:
        if not self._path.exists():
            return []
        try:
            data = json.loads(self._path.read_text())
            if not isinstance(data, list):
                return []
            return data
        except Exception as e:
            log.warning("Could not parse %s, starting fresh: %s", self._path, e)
            return []
