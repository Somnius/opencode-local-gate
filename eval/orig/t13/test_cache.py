import sys
sys.path.insert(0, ".")
from cache import TTLCache
class Clock:
    def __init__(self): self.t = 0
    def __call__(self): return self.t
def test_basic_and_expiry():
    c = Clock(); k = TTLCache(2, 10, c)
    k.put("a", 1); assert k.get("a") == 1
    c.t = 10; assert k.get("a") is None and len(k) == 0
def test_lru_eviction():
    c = Clock(); k = TTLCache(2, 100, c)
    k.put("a", 1); k.put("b", 2); k.get("a"); k.put("c", 3)
    assert k.get("b") is None and k.get("a") == 1 and k.get("c") == 3
def test_expired_removed_before_lru():
    c = Clock(); k = TTLCache(2, 10, c)
    k.put("a", 1); c.t = 5; k.put("b", 2); c.t = 12
    k.put("c", 3)
    assert k.get("b") == 2 and k.get("c") == 3 and len(k) == 2
def test_replace_restarts_ttl():
    c = Clock(); k = TTLCache(2, 10, c)
    k.put("a", 1); c.t = 8; k.put("a", 2); c.t = 15
    assert k.get("a") == 2
