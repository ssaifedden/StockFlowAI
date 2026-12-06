from django.core.serializers.json import DjangoJSONEncoder
import json,urllib.error,urllib.request
from django.conf import settings
from rest_framework.exceptions import ValidationError,APIException
class RemoteUnavailable(APIException):
 status_code=503
 default_detail="A required domain service is unavailable."
def call(base,path,*,method="GET",payload=None,internal=False):
 headers={"Accept":"application/json"}
 if payload is not None: headers["Content-Type"]="application/json"
 if internal:
  if not settings.SERVICE_SHARED_SECRET: raise RemoteUnavailable("Internal service credential is missing.")
  headers["X-Service-Token"]=settings.SERVICE_SHARED_SECRET
 req=urllib.request.Request(base+path,data=json.dumps(payload,cls=DjangoJSONEncoder).encode() if payload is not None else None,headers=headers,method=method)
 try:
  with urllib.request.urlopen(req,timeout=5) as response:
   raw=response.read(); return json.loads(raw.decode()) if raw else {}
 except urllib.error.HTTPError as exc:
  try: data=json.loads(exc.read().decode())
  except Exception: data={}
  raise ValidationError(data.get("detail") or data.get("error") or f"Remote service returned HTTP {exc.code}.")
 except (urllib.error.URLError,TimeoutError,ValueError) as exc: raise RemoteUnavailable() from exc
def catalog_product(product_id,company_id,token=None):
 data=call(settings.CATALOG_SERVICE_URL,f"/api/catalog/internal/product/{product_id}/",internal=True)
 if int(data.get("company_id",-1))!=int(company_id) or not data.get("is_active",True): raise ValidationError("Product unavailable for this company.")
 return data
def crm_supplier(supplier_id,company_id,token=None):
 data=call(settings.SUPPLIER_SERVICE_URL,f"/api/crm/internal/supplier/{supplier_id}/",internal=True)
 if int(data.get("company_id",-1))!=int(company_id) or not data.get("is_active",True): raise ValidationError("Supplier unavailable for this company.")
 return data
def inventory_stock_many(*,direction,company_id,warehouse_id,items,idempotency_key,created_by,reference,notes):
 return call(settings.INVENTORY_SERVICE_URL,"/api/inventory/internal/stock-many/",method="POST",internal=True,payload={"direction":direction,"company_id":company_id,"warehouse_id":warehouse_id,"items":items,"idempotency_key":idempotency_key,"created_by":created_by,"reference":reference,"notes":notes})


def document_snapshot(document_id, company_id):
 return call(
  settings.DOCUMENT_SERVICE_URL,
  "/api/documents/internal/" + str(document_id) + "/snapshot/?company_id=" + str(company_id),
  internal=True,
 )
