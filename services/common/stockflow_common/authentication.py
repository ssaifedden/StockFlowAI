"""Token authentication shared by every service except Auth itself.

Each request carries ``Authorization: Token <key>``. The service asks Auth Service
(``POST /api/auth/internal/introspect/``, protected by the service secret) who the token
belongs to, and DRF receives a ``Principal`` with the company, roles and permissions.

Active answers are kept in memory for ``AUTH_INTROSPECTION_CACHE_SECONDS`` (default 30)
so a page that fires ten API calls costs one call to Auth, not ten. The trade-off: after
a logout, a new sign-in (which replaces the old token) or a role change, the old answer
can still be used for up to that many seconds. Rejected tokens are never cached. Set the
value to 0 to ask Auth on every request.
"""
import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import APIException, AuthenticationFailed

DEFAULT_CACHE_SECONDS = 30
MAX_CACHED_TOKENS = 5000


class AuthServiceUnavailable(APIException):
    status_code = 503
    default_detail = "Authentication service is unavailable."


@dataclass(frozen=True)
class Principal:
    id: int
    company_id: int
    email: str
    full_name: str
    roles: tuple
    permissions: frozenset
    is_authenticated: bool = True


class _IntrospectionCache:
    """Per-process cache: token hash -> (expires_at, principal). Tokens themselves are not kept."""

    def __init__(self):
        self._entries = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def get(self, token):
        key = self._key(token)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if entry[0] <= time.monotonic():
                del self._entries[key]
                return None
            return entry[1]

    def put(self, token, principal, ttl):
        now = time.monotonic()
        with self._lock:
            if len(self._entries) >= MAX_CACHED_TOKENS:
                for key in [key for key, (expires, _) in self._entries.items() if expires <= now]:
                    del self._entries[key]
                while len(self._entries) >= MAX_CACHED_TOKENS:
                    del self._entries[next(iter(self._entries))]  # oldest insertion first
            self._entries[self._key(token)] = (now + ttl, principal)

    def clear(self):
        with self._lock:
            self._entries.clear()

    def __len__(self):
        return len(self._entries)


introspection_cache = _IntrospectionCache()


def cache_seconds():
    return max(0, int(getattr(settings, "AUTH_INTROSPECTION_CACHE_SECONDS", DEFAULT_CACHE_SECONDS)))


def introspect(token):
    """Ask Auth Service who owns ``token``; returns a Principal or raises."""
    secret = settings.AUTH_SERVICE_SHARED_SECRET
    if not secret:
        raise AuthServiceUnavailable("AUTH_SERVICE_SHARED_SECRET is not configured.")
    req = urllib.request.Request(
        f"{settings.AUTH_SERVICE_URL}/api/auth/internal/introspect/",
        data=json.dumps({"token": token}).encode(),
        headers={"X-Service-Token": secret, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3) as response:
            data = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise AuthenticationFailed("Token introspection denied.") from exc
        raise AuthServiceUnavailable() from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise AuthServiceUnavailable() from exc

    # The demo seeder and the frontend recognise this exact message to sign in again.
    if not data.get("active"):
        raise AuthenticationFailed("Invalid or inactive token.")
    claims = data.get("user") or {}
    try:
        return Principal(
            id=int(claims["id"]),
            company_id=int(claims["company_id"]),
            email=claims["email"],
            full_name=claims["full_name"],
            roles=tuple(claims.get("roles") or ()),
            permissions=frozenset(claims.get("permissions") or ()),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise AuthenticationFailed("Invalid identity claims.") from exc


class AuthServiceAuthentication(BaseAuthentication):
    keyword = "Token"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if len(parts) != 2 or parts[0].lower() != b"token":
            raise AuthenticationFailed("Invalid authorization header.")
        try:
            token = parts[1].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AuthenticationFailed("Invalid authorization header.") from exc

        ttl = cache_seconds()
        principal = introspection_cache.get(token) if ttl else None
        if principal is None:
            principal = introspect(token)
            if ttl:
                introspection_cache.put(token, principal, ttl)
        return principal, {"token": token}

    def authenticate_header(self, request):
        return self.keyword
