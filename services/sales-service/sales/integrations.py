from django.core.serializers.json import DjangoJSONEncoder
import json,urllib.error,urllib.request
from django.conf import settings
from django.core.exceptions import ValidationError
def _call(base,path,*,method="GET",payload=None,token=None,internal=False):
 headers={"Accept":"application/json"}
 if payload is not None: headers["Content-Type"]="application/json"
 if token: headers["Authorization"]="Token "+token
 if internal:
  if not settings.SERVICE_SHARED_SECRET: raise ValidationError("Internal service authentication is not configured.")
  headers["X-Service-Token"]=settings.SERVICE_SHARED_SECRET
 req=urllib.request.Request(base+path,data=json.dumps(payload,cls=DjangoJSONEncoder).encode() if payload is not None else None,headers=headers,method=method)
 try:
  with urllib.request.urlopen(req,timeout=5) as response:
   raw=response.read(); return json.loads(raw.decode()) if raw else {}
 except urllib.error.HTTPError as exc:
  try: detail=json.loads(exc.read().decode())
  except Exception: detail={}
  raise ValidationError(detail.get("detail") or detail.get("error") or f"Remote service returned HTTP {exc.code}.")
 except (urllib.error.URLError,TimeoutError,ValueError) as exc:
  raise ValidationError("A required domain service is unavailable; the Sales operation was not completed.") from exc
def catalog_product(product_id,company_id,token):
 data=_call(settings.CATALOG_SERVICE_URL,f"/api/catalog/internal/product/{product_id}/",internal=True)
 if int(data.get("company_id",-1))!=int(company_id) or not data.get("is_active",True): raise ValidationError(f"Product {product_id} is unavailable for this company.")
 return data
def crm_customer(customer_id,company_id,token):
 data=_call(settings.CRM_SERVICE_URL,f"/api/crm/internal/customer/{customer_id}/",internal=True)
 if int(data.get("company_id",-1))!=int(company_id) or not data.get("is_active",True): raise ValidationError("Customer not found, inactive, or outside this company.")
 return data
def inventory_default_warehouse(company_id):
 return _call(settings.INVENTORY_SERVICE_URL,"/api/inventory/internal/default-warehouse/",method="POST",payload={"company_id":company_id},internal=True)
def inventory_stock_operation(company_id,idempotency_key):
 return _call(settings.INVENTORY_SERVICE_URL,"/api/inventory/internal/stock-operation/",method="POST",payload={"company_id":company_id,"idempotency_key":idempotency_key},internal=True)
def inventory_stock_many(*,direction,company_id,warehouse_id,items,idempotency_key,created_by,reference,notes,allow_inactive_products=False):
 return _call(settings.INVENTORY_SERVICE_URL,"/api/inventory/internal/stock-many/",method="POST",payload={"direction":direction,"company_id":company_id,"warehouse_id":warehouse_id,"items":items,"idempotency_key":idempotency_key,"created_by":created_by,"reference":reference,"notes":notes,"allow_inactive_products":allow_inactive_products},internal=True)

def auth_company(company_id):
 """Company identity printed on invoices (Auth service, internal route)."""
 secret=settings.AUTH_SERVICE_SHARED_SECRET
 if not secret: raise ValidationError("Auth Service shared secret is not configured.")
 req=urllib.request.Request(f"{settings.AUTH_SERVICE_URL}/api/auth/internal/company/{int(company_id)}/",headers={"Accept":"application/json","X-Service-Token":secret})
 try:
  with urllib.request.urlopen(req,timeout=5) as response: return json.loads(response.read().decode())
 except (urllib.error.URLError,TimeoutError,ValueError) as exc:
  raise ValidationError("The company profile is unavailable.") from exc
