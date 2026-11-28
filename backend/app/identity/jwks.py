from threading import Lock
from time import monotonic

from jwt import PyJWK, PyJWKClient


class SigningKeys:
    """Bound refresh traffic even when callers send unknown key IDs."""

    def __init__(self, url: str):
        self._source = PyJWKClient(url, cache_jwk_set=False, timeout=5)
        self._lock = Lock()
        self._keys: dict[str, PyJWK] = {}
        self._expires = self._refresh_after = 0.0

    def key_for(self, kid: str):
        with self._lock:
            now = monotonic()
            if kid in self._keys and now < self._expires:
                return self._keys[kid].key
            if now >= self._refresh_after:
                self._refresh_after = now + 15
                self._keys = {key.key_id: key for key in self._source.get_signing_keys()}
                self._expires = monotonic() + 300
            if now < self._expires and kid in self._keys:
                return self._keys[kid].key
            return None
