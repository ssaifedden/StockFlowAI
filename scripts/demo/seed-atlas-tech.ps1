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
Write-Host "1/4 Seeding catalog categories and products..."
Invoke-Compose @("exec","-T","catalog-service","python","manage.py","seed_demo_data","--company-id",$CompanyId)
Write-Host "2/4 Reading stable catalog product IDs..."
$code = "import json; from catalog.models import Product; print('PRODUCT_MAP='+json.dumps({p.sku:p.id for p in Product.objects.filter(company_id=$CompanyId, sku__startswith='AT-')}))"
$output = & docker @Compose exec -T catalog-service python manage.py shell -c $code
if ($LASTEXITCODE -ne 0) { throw "Could not read catalog product IDs." }
$line = $output | Where-Object { $_ -match '^PRODUCT_MAP=' } | Select-Object -Last 1
if (-not $line) { throw "Catalog did not return the product ID map." }
$productMap = $line.Substring("PRODUCT_MAP=".Length)
Write-Host "3/4 Seeding CRM customers and suppliers..."
Invoke-Compose @("exec","-T","crm-service","python","manage.py","seed_demo_data","--company-id",$CompanyId)
Write-Host "4/4 Seeding warehouses and opening stock..."
Invoke-Compose @("exec","-T","inventory-service","python","manage.py","seed_demo_data","--company-id",$CompanyId,"--product-map",$productMap)
Write-Host ""
Write-Host "Core demo data seeded successfully for company_id=$CompanyId."
Write-Host "Created/updated: 6 categories, 7 products, 4 customers, 2 suppliers, 2 warehouses, 7 opening stock balances."
Write-Host "This script preserves existing users, roles, permissions, tokens, and unrelated tenant data."
