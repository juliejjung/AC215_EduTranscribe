"""Bounded, short-lived reads owned by one browser session, never global."""
from collections import OrderedDict
from copy import deepcopy
import time


class SessionReadCache:
    def __init__(self, max_bytes=16 * 1024 * 1024, max_entries=24):
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        self.items = OrderedDict()
        self.size = 0

    def clear(self):
        self.items.clear()
        self.size = 0

    def _remove(self, key):
        entry = self.items.pop(key, None)
        if entry is not None:
            self.size -= entry[2]

    def get(self, key, loader, ttl=15):
        now = time.monotonic()
        # Expired values must not accumulate or be returned after a failed read.
        for old_key, entry in list(self.items.items()):
            if entry[0] <= now:
                self._remove(old_key)
        if key in self.items:
            self.items.move_to_end(key)
            return deepcopy(self.items[key][1])
        value = loader()
        size = len(value) if isinstance(value, bytes) else len(repr(value).encode("utf-8"))
        if size <= self.max_bytes:
            while self.items and (self.size + size > self.max_bytes or len(self.items) >= self.max_entries):
                self._remove(next(iter(self.items)))
            self.items[key] = (time.monotonic() + ttl, deepcopy(value), size)
            self.size += size
        return value
