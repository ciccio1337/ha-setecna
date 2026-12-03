"""Stub di test per lru-dict (non compilabile su Windows senza compilatore C)."""
from collections import OrderedDict
class LRU(OrderedDict):
    def __init__(self, size, *a, **k):
        self._size = size; super().__init__(*a, **k)
    def __getitem__(self, k):
        v = super().__getitem__(k); self.move_to_end(k); return v
    def __setitem__(self, k, v):
        super().__setitem__(k, v); self.move_to_end(k)
        while len(self) > self._size: self.popitem(last=False)
    def get_size(self): return self._size
    def set_size(self, n):
        self._size = n
        while len(self) > n: self.popitem(last=False)
    def peek_first_item(self): return next(iter(self.items()), None)
    def peek_last_item(self): return next(reversed(self.items()), None)
    def has_key(self, k): return k in self
