"""Run state stored inside the vault (.vaultbeat/state.json), so it travels with the git repo."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

MAX_SEEN = 5000


class State:
    def __init__(self, vault: Path):
        self.path = Path(vault) / ".vaultbeat" / "state.json"
        self.data: dict = {"sources": {}}
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            self.data.setdefault("sources", {})

    def _src(self, source: str) -> dict:
        return self.data["sources"].setdefault(source, {"seen": [], "last_run": None})

    def is_first_run(self, source: str) -> bool:
        return not self._src(source)["seen"]

    def seen(self, source: str) -> set[str]:
        return set(self._src(source)["seen"])

    def mark_seen(self, source: str, ids: list[str]) -> None:
        s = self._src(source)
        # newest first, de-duplicated, capped
        merged = list(dict.fromkeys(list(ids) + s["seen"]))
        s["seen"] = merged[:MAX_SEEN]
        s["last_run"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
