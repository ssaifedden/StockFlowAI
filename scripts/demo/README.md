# Demo data

`seed_demo.py` fills an **empty** stack with a fictional Moroccan IT distributor,
**Zellige Tech Distribution SARL**, and 90 days of activity ending today. Every name,
ICE number, address, barcode and e-mail (reserved `.test` domain) is invented.

## Full reset and reseed

From the repository root (PowerShell):

```powershell
$env:COMPOSE_BAKE = "false"
$compose = "docker compose --env-file .env -f infra/docker-compose.microservices.yml"
iex "$compose down -v"                       # deletes ALL service databases and documents
iex "$compose up -d --build --wait"
iex "$compose exec -T auth-service python manage.py seed_demo_company" > test-users-credentials.txt
python scripts/demo/seed_demo.py              # about 5–10 minutes
```

The script needs only the Python standard library. It reads the passwords from
`test-users-credentials.txt` (never printed) and talks to the gateway on
`http://127.0.0.1:8080/api` (`--base-url` to change).

## A second company (multi-company test)

A second fictional company, **Atlas Hygiène & Emballage SARL** (hygiene and packaging distributor
in Tangier, products `AH-…`), can be added next to Zellige Tech without touching it:

```powershell
iex "$compose exec -T auth-service python manage.py seed_demo_company --profile atlas" > test-users-credentials-atlas.txt
python scripts/demo/seed_demo.py --profile atlas
```

It has its own three accounts (ADMIN, MANAGER, EMPLOYEE on `atlas-hygiene.test`), 3 warehouses,
16 products, 8 customers and 4 suppliers. Orders to two suppliers stop 30 days before today, so
the AI page has real stock-out risks and order proposals. Nobody should use the app while a
seed runs: every timestamp written during the run is re-dated.

## What gets created

| Area | Content |
|---|---|
| Inventory | 3 warehouses (Bouskoura central depot, Rabat, Marrakech), opening stock, transfers to the branches, one cycle count with variances, minimum stock levels |
| Catalogue | 7 categories, 25 products (laptops, desktops, screens, printing, network, accessories, storage) with VAT 20 % |
| CRM | 10 business customers with credit limits, 4 suppliers with lead times |
| Purchasing | purchase orders twice a week, approved by the admin, received by the warehouse employee; one supplier return; today: one order awaiting approval, one draft, one cancelled |
| Sales | ~1–3 orders per working day, confirmed (stock deducted by the saga) and invoiced; payments by transfer, cheque, card or cash following each customer's terms, some deposits, overdue and open invoices; one voided invoice, a few cancelled and draft orders |
| Documents | supplier invoices and delivery notes (PDF) for receipts, monthly bank statements, an expense receipt |
| Reporting and audit | produced by the services' own events |

## How the dates work

All records are created through the real APIs, so every business rule, saga,
outbox event, reporting fact and audit entry comes from the services. The APIs stamp
records with the current time, so the script times each simulated action and
then runs a small generic step in each service container that moves every timestamp
written during that action to its simulated business date. Invoice issue and due dates
(plain dates) are set from the issue time and each customer's payment terms.
