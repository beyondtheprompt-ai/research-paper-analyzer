"""Bounded private-beta paper store. Run Flask with one process."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Event, RLock, Thread
from time import monotonic
from typing import Callable
from uuid import uuid4


@dataclass
class Paper:
    owner: str
    path: Path
    expires: float
    result: dict | None = None
    busy: bool = False


class PaperStore:
    def __init__(self, root: Path, ttl: int = 2700, capacity: int = 12,
                 clock: Callable[[], float] = monotonic):
        self.root = root
        self.ttl = ttl
        self.capacity = capacity
        self.clock = clock
        self._papers: dict[str, Paper] = {}
        self._lock = RLock()
        self._stop = Event()

    def start_cleanup(self):
        def sweep():
            while not self._stop.wait(30):
                self.purge()
        Thread(target=sweep, name="expired-paper-cleanup", daemon=True).start()

    def _forget(self, key):
        item = self._papers.pop(key)
        item.path.unlink(missing_ok=True)

    def purge(self):
        with self._lock:
            expired = [key for key, item in self._papers.items()
                       if item.expires <= self.clock() and not item.busy]
            for key in expired:
                self._forget(key)

    def add(self, owner: str, path: Path) -> str | None:
        with self._lock:
            self.purge()
            if len(self._papers) >= self.capacity:
                return None
            if sum(item.owner == owner for item in self._papers.values()) >= 3:
                return None
            key = uuid4().hex
            self._papers[key] = Paper(owner, path, self.clock() + self.ttl)
            return key

    def get(self, owner: str, key: object):
        if not isinstance(key, str) or len(key) != 32:
            return None
        with self._lock:
            self.purge()
            item = self._papers.get(key)
            return item if item and item.owner == owner and item.expires > self.clock() else None

    def begin(self, owner: str, key: str):
        with self._lock:
            item = self.get(owner, key)
            if not item or item.busy or sum(p.busy for p in self._papers.values()) >= 2:
                return None
            item.busy = True
            item.result = None
            return item

    def finish(self, item: Paper, result: dict | None):
        with self._lock:
            item.result = result
            item.busy = False
            self.purge()

    def delete(self, owner: str, key: str) -> str:
        with self._lock:
            item = self.get(owner, key)
            if not item:
                return "not_found"
            if item.busy:
                return "busy"
            self._forget(key)
            return "deleted"
