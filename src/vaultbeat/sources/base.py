from __future__ import annotations

from typing import Protocol

from ..models import Item
from ..state import State


class Source(Protocol):
    name: str          # key used in state.json and note frontmatter
    inbox_dir: str     # vault-relative folder for this source's notes

    def fetch_new(self, state: State) -> list[Item]:
        """Return items not yet seen, newest first. Must not mutate state."""
        ...
