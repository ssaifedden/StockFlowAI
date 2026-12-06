"""Reads from peer services with the caller's own token, so their permission and tenant checks apply."""
import json
import urllib.error
import urllib.request

from django.conf import settings
from rest_framework.exceptions import APIException, NotFound, PermissionDenied


class PeerUnavailable(APIException):
    status_code = 503
    default_detail = "A service needed for the forecast is unavailable. Please retry in a moment."


def peer_get(base_url, path, token, *, optional=False):
    request = urllib.request.Request(
        f"{base_url}{path}", headers={"Authorization": f"Token {token}", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        if optional:
            return None
        if exc.code == 403:
            raise PermissionDenied("Your account cannot read the data this forecast needs.") from exc
        if exc.code == 404:
            raise NotFound() from exc
        raise PeerUnavailable() from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        if optional:
            return None
        raise PeerUnavailable() from exc


def _rows(data):
    if isinstance(data, dict):
        return data.get("results", [])
    return data or []


def products(token):
    return _rows(peer_get(settings.CATALOG_SERVICE_URL, "/api/catalog/products/", token))


def product(token, product_id):
    return peer_get(settings.CATALOG_SERVICE_URL, f"/api/catalog/products/{product_id}/", token)


def stock_balances(token):
    return _rows(peer_get(settings.INVENTORY_SERVICE_URL, "/api/inventory/stock-balances/", token))


def suppliers(token):
    """Optional: without VIEW_SUPPLIERS the proposal still works, without supplier names and lead times."""
    return _rows(peer_get(settings.CRM_SERVICE_URL, "/api/crm/suppliers/", token, optional=True))
