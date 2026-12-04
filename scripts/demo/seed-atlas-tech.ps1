param(
    [Parameter(Mandatory=$true)][ValidateRange(1,2147483647)][int]$CompanyId
)
$ErrorActionPreference = "Stop"
$Compose = @("compose", "--env-file", ".env", "-f", "infra/docker-compose.microservices.yml")
function Invoke-Compose {
    param([string[]]$ComposeArgs)
    & docker @Compose @ComposeArgs
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose command failed: docker $($Compose -join ' ') $($ComposeArgs -join ' ')" }
}
function Get-ComposeValue {
    param([string]$Service,[string]$Code,[string]$Prefix)
    $output = & docker @Compose exec -T $Service python manage.py shell -c $Code
    if ($LASTEXITCODE -ne 0) { throw "Could not query IDs from $Service." }
    $line = $output | Where-Object { $_ -match "^$Prefix=" } | Select-Object -Last 1
    if (-not $line) { throw "$Service did not return $Prefix." }
    return $line.Substring($Prefix.Length + 1)
}
Write-Host "[0/9] Sync permission catalog and grant the existing ADMIN role full access"
Invoke-Compose @("exec","-T","auth-service","python","manage.py","sync_permission_codes","--grant-admin")
Write-Host "[1/9] Catalog: categories and products"
Invoke-Compose @("exec","-T","catalog-service","python","manage.py","seed_demo_data","--company-id",$CompanyId)
$productMap = Get-ComposeValue "catalog-service" "import json; from catalog.models import Product; print('PRODUCT_MAP='+json.dumps({p.sku:p.id for p in Product.objects.filter(company_id=$CompanyId,sku__startswith='AT-')}))" "PRODUCT_MAP"
Write-Host "[2/9] CRM: customers and suppliers"
Invoke-Compose @("exec","-T","crm-service","python","manage.py","seed_demo_data","--company-id",$CompanyId)
$customerMap = Get-ComposeValue "crm-service" "import json; from crm.models import Customer; emails={'CUS-001':'achats@novatek.demo','CUS-002':'contact@pixel-office.demo','CUS-003':'orders@nextgen-gaming.demo','CUS-004':'info@alamal-it.demo'}; rows={x.email:x.id for x in Customer.objects.filter(company_id=$CompanyId,email__in=list(emails.values()))}; print('CUSTOMER_MAP='+json.dumps({k:rows[v] for k,v in emails.items() if v in rows}))" "CUSTOMER_MAP"
$supplierMap = Get-ComposeValue "crm-service" "import json; from crm.models import Supplier; emails={'SUP-TECH-001':'sales@maghreb-supply.demo','SUP-DIGI-002':'orders@digital-components.demo'}; rows={x.email:x.id for x in Supplier.objects.filter(company_id=$CompanyId,email__in=list(emails.values()))}; print('SUPPLIER_MAP='+json.dumps({k:rows[v] for k,v in emails.items() if v in rows}))" "SUPPLIER_MAP"
Write-Host "[3/9] Inventory: warehouses, opening balances and movements"
Invoke-Compose @("exec","-T","inventory-service","python","manage.py","seed_demo_data","--company-id",$CompanyId,"--product-map",$productMap)
$warehouseId = Get-ComposeValue "inventory-service" "from inventory.models import Warehouse; w=Warehouse.objects.get(company_id=$CompanyId,name='Depot principal - Casablanca'); print('WAREHOUSE_ID='+str(w.id))" "WAREHOUSE_ID"
Write-Host "[4/9] Sales: orders, invoices and payments"
Invoke-Compose @("exec","-T","sales-service","python","manage.py","seed_demo_data","--company-id",$CompanyId,"--customer-map",$customerMap,"--product-map",$productMap)
Write-Host "[5/9] Purchases: purchase orders and goods receipt history"
Invoke-Compose @("exec","-T","purchases-service","python","manage.py","seed_demo_data","--company-id",$CompanyId,"--supplier-map",$supplierMap,"--product-map",$productMap,"--warehouse-id",$warehouseId)
Write-Host "[6/9] Reporting: sales, purchases and inventory projections"
Invoke-Compose @("exec","-T","reporting-service","python","manage.py","seed_demo_data","--company-id",$CompanyId,"--product-map",$productMap)
Write-Host "[7/9] Verifying seeded row counts"
Invoke-Compose @("exec","-T","catalog-service","python","manage.py","shell","-c","from catalog.models import Product,Category; print('Catalog:',Category.objects.filter(company_id=$CompanyId).count(),'categories,',Product.objects.filter(company_id=$CompanyId,sku__startswith='AT-').count(),'demo products')")
Invoke-Compose @("exec","-T","crm-service","python","manage.py","shell","-c","from crm.models import Customer,Supplier; print('CRM:',Customer.objects.filter(company_id=$CompanyId,email__endswith='.demo').count(),'demo customers,',Supplier.objects.filter(company_id=$CompanyId,email__endswith='.demo').count(),'demo suppliers')")
Invoke-Compose @("exec","-T","sales-service","python","manage.py","shell","-c","from sales.models import SalesOrder,SalesInvoice,InvoicePayment; print('Sales:',SalesOrder.objects.filter(company_id=$CompanyId,order_number__startswith='SO-DEMO-').count(),'orders,',SalesInvoice.objects.filter(company_id=$CompanyId,invoice_number__startswith='INV-DEMO-').count(),'invoices,',InvoicePayment.objects.filter(company_id=$CompanyId,idempotency_key__startswith='atlas-demo-').count(),'payments')")
Invoke-Compose @("exec","-T","purchases-service","python","manage.py","shell","-c","from purchases.models import PurchaseOrder,GoodsReceipt; print('Purchases:',PurchaseOrder.objects.filter(company_id=$CompanyId,order_number__startswith='PO-DEMO-').count(),'orders,',GoodsReceipt.objects.filter(company_id=$CompanyId,idempotency_key__startswith='atlas-demo-').count(),'receipts')")
Write-Host "Done. Demo data is seeded; existing users, user-role assignments and unrelated tenant records are preserved. Existing ADMIN roles receive the synchronized permission catalog."
