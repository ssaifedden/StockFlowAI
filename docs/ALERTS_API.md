# Alerts API

Each service that owns the data reports its own alerts. There is no central alert store. The
frontend asks each service the user may see, and the daily e-mail digest (Auth Service) does the
same through the internal routes.

| Endpoint | Permission | Alert types |
|---|---|---|
| `GET /api/inventory/alerts/` | `VIEW_STOCK` | `OUT_OF_STOCK`, `LOW_STOCK` |
| `GET /api/sales/alerts/` | `VIEW_INVOICES` (sagas need `MANAGE_SALES`) | `OVERDUE_INVOICE`, `FAILED_SAGA`, `STUCK_SAGA` |
| `GET /api/purchases/alerts/` | `VIEW_PURCHASES` (sagas need `MANAGE_PURCHASES`) | `SUPPLIER_INVOICE_TO_REVIEW`, `FAILED_SAGA`, `STUCK_SAGA` |

Internal routes for the digest: `GET /api/<svc>/internal/alerts/?company_id=<id>` with header
`X-Service-Token`. They return every alert type, and the gateway blocks them.

## Response

```json
{
  "service": "sales",
  "generated_at": "2026-12-06T09:00:00Z",
  "count": 2,
  "alerts": [
    {
      "id": "overdue-invoice-42",
      "type": "OVERDUE_INVOICE",
      "severity": "HIGH",
      "since": "2026-10-30",
      "link": "/payments",
      "data": {
        "invoice_id": 42,
        "invoice_number": "FAC-2026-0042",
        "customer_name": "…",
        "due_date": "2026-10-30",
        "days_overdue": 37,
        "outstanding": "12000.00",
        "currency": "MAD"
      }
    }
  ]
}
```

- `id` is stable for as long as the alert exists. The frontend uses it to remember what was dismissed.
- `severity` is `HIGH`, `MEDIUM` or `LOW`. Alerts are sorted HIGH first, then by `since`, oldest first.
- `since` is an ISO date or date-time, or `null`.
- `link` is a frontend route.
- The API sends no text. The frontend builds the message from `type` and `data`, in English, French or Arabic.

## `data` per type

| Type | Severity | `data` |
|---|---|---|
| `OUT_OF_STOCK` | HIGH | `balance_id`, `product_id`, `warehouse_id`, `warehouse_name`, `quantity`, `minimum_stock` (quantity ≤ 0) |
| `LOW_STOCK` | MEDIUM | the same fields (0 < quantity ≤ minimum) |
| `OVERDUE_INVOICE` | HIGH when more than 30 days overdue, otherwise MEDIUM | `invoice_id`, `invoice_number`, `customer_name`, `due_date`, `days_overdue`, `outstanding`, `currency` |
| `FAILED_SAGA` | HIGH | `saga_id`, `saga_type`, `aggregate_type`, `aggregate_id`, `attempts`, `last_error` (≤ 200 characters) |
| `STUCK_SAGA` | MEDIUM | the same fields as `FAILED_SAGA`, plus `status`. A saga is stuck when it is in RETRY after 3 or more attempts, or PENDING/RUNNING with no progress for 15 minutes. |
| `SUPPLIER_INVOICE_TO_REVIEW` | LOW, MEDIUM after 7 days | `draft_id`, `invoice_number`, `supplier_id`, `total`, `currency`, `purchase_order_id`, `age_days` |

Products and suppliers are sent as ids. The frontend shows their names from the Catalog and CRM lists it already loads.
