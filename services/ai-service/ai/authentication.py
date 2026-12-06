import json, urllib.error, urllib.request
from dataclasses import dataclass
from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed, APIException
class AuthUnavailable(APIException):
    status_code = 503
    default_detail = "Authentication service is unavailable."
@dataclass
class Principal:
    id:int
    company_id:int
    email:str
    full_name:str
    roles:tuple
    permissions:frozenset
    is_authenticated:bool=True
class AuthServiceAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts=get_authorization_header(request).split()
        if not parts: return None
        if len(parts)!=2 or parts[0].lower()!=b"token": raise AuthenticationFailed("Invalid authorization header.")
        secret=settings.AUTH_SERVICE_SHARED_SECRET
        if not secret: raise AuthUnavailable("Auth Service shared secret is not configured.")
        req=urllib.request.Request(f"{settings.AUTH_SERVICE_URL}/api/auth/internal/introspect/",data=json.dumps({"token":parts[1].decode()}).encode(),headers={"X-Service-Token":secret,"Content-Type":"application/json"},method="POST")
        try:
            with urllib.request.urlopen(req,timeout=3) as response: data=json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            if exc.code in (401,403): raise AuthenticationFailed("Token introspection denied.") from exc
            raise AuthUnavailable() from exc
        except (urllib.error.URLError,TimeoutError,ValueError) as exc: raise AuthUnavailable() from exc
        if not data.get("active"): raise AuthenticationFailed("Invalid or inactive token.")
        c=data.get("user") or {}
        try: user=Principal(int(c["id"]),int(c["company_id"]),c["email"],c["full_name"],tuple(c.get("roles") or ()),frozenset(c.get("permissions") or ()))
        except (KeyError,TypeError,ValueError) as exc: raise AuthenticationFailed("Invalid identity claims.") from exc
        return user, {"token":parts[1].decode()}
