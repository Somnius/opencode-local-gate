Implement class TTLCache in cache.py.
- TTLCache(capacity, ttl, clock): clock is a zero-argument function returning the current time in seconds.
- put(key, value): stores the value; it expires ttl seconds after the put. If the cache is full, evict the least recently used non-expired entry (expired entries are removed first).
- get(key, default=None): returns the value, or default if missing or expired. A successful get marks the entry as most recently used. An expired entry is removed on access.
- A put of an existing key replaces the value and restarts its ttl, and marks it most recently used.
- len(cache) returns the number of non-expired entries.
