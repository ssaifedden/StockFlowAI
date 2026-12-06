# AI Service — explainable replenishment

Forecasts customer demand per product and proposes what to reorder, when and how much.
Every proposal comes with the numbers it was built from, and **nothing is ordered automatically**:
the frontend turns the proposals a person selects into draft purchase orders through the Purchases API,
so the usual submit/approve rules and the audit trail still apply.

| | |
|---|---|
| Gateway prefix | `/api/ai/` |
| Database | `stockflow_ai` (projections only, rebuilt from events) |
| Workers | `ai-event-consumer`: backfills history from Reporting, then consumes live events |
| Permission | `VIEW_STOCK` (creating the orders needs `MANAGE_PURCHASES` on the Purchases API) |

## Data it uses

The service owns no business data. It keeps three projections, fed by events (queue `stockflow.ai`):

| Projection | Events | Meaning |
|---|---|---|
| `DemandEvent` | `inventory.stock_out.completed` with key `sales-order-*-confirm-*` (+), `inventory.stock_in.completed` with key `sales-order-*-cancel-*` (−) | Units leaving stock for customers, per product, warehouse and time |
| `PurchaseLine` | `purchases.order.approved`, `purchases.goods_receipt.completed`, `purchases.order.cancelled` | Quantity still on order, last supplier and unit cost per product |
| `ReceiptSample` | `purchases.goods_receipt.completed` | Approval → receipt time: the **measured** supplier lead time |

When the service starts after events were already published, `python manage.py backfill_ai_from_reporting`
replays the history kept by Reporting (`GET /api/reports/internal/facts/`, service secret, hidden by the gateway).
Events go through the same Inbox as the live consumer, so running it twice applies nothing twice.

Current stock, minimum stock, product names and supplier settings are read at request time from Inventory,
Catalog and CRM **with the caller's own token**, so their permission and tenant checks still apply.

## Method (`ai/forecasting.py`, `ai/replenishment.py`)

1. **Daily demand history**, last 90 days (`AI_HISTORY_DAYS`).
2. **Three candidate models**:
   - 28-day moving average (baseline);
   - exponential smoothing of weekly demand, spread over the week with a weekday profile;
   - Croston-SBA, for products sold on few days (intermittent demand);
   - **machine learning** (`ai/ml.py`): one scikit-learn `GradientBoostingRegressor` trained on all the company's
     products at once (a single product has too little history). Each sample is a product on a past day; the
     features are what was known that day, divided by the product's 28-day mean so products of any size train
     together (7/14/28-day means, variability, share of days without sales, days since the last sale, trend,
     week ahead); the target is the mean daily demand of the following week 1 to 4. Needs at least 3 products
     with sales and 150 samples, otherwise it is skipped. Trained models are cached on the exact data.
3. **Backtest:** each model is fitted without the last 28 days, then scored on them with **WAPE on weekly totals**
   (Σ|actual − forecast| / Σ actual; unlike MAPE it works when a period has no sales). Daily WAPE breaks ties,
   then the baseline wins. The best model is refitted on the whole history. Every score is returned.
   The ML model takes part in the same backtest: one copy is trained without the last 28 days to score it,
   another on the whole history to forecast. It is chosen for a product only when it scores best there.
4. **Lead time** L: mean measured approval→receipt time of the product's last supplier; otherwise the supplier's
   `lead_time_days` in CRM; otherwise 7 days (`AI_DEFAULT_LEAD_TIME_DAYS`), flagged `LEAD_TIME_ASSUMED`.
5. **Proposal**, with d = forecast daily demand, σ = standard deviation of daily demand (56 days), R = 14-day review period:

   | | |
   |---|---|
   | Safety stock | SS = 1.645 · σ · √L (95 % cycle service level) |
   | Reorder point | ROP = max(d · L + SS, minimum stock) |
   | Order-up-to level | S = max(d · (L + R) + SS, minimum stock + d · R) |
   | Position | on hand (all warehouses) + still on order |
   | Suggested quantity | ⌈S − position⌉ when position ≤ ROP, else 0 |
   | Risk | HIGH if position < d · L (stock-out before a delivery could arrive), MEDIUM if position ≤ ROP, LOW otherwise, NO_DEMAND without demand |

### Measured accuracy (`python manage.py evaluate_forecasting [--company <id>]`, or `--synthetic --days 90 --seeds 5`)

Mean weekly WAPE, lower is better:

| Data | Moving average | Smoothing | Croston-SBA | Gradient boosting |
|---|---|---|---|---|
| Demo company (90 days, 24 products backtested) | 107.5 % | 107.9 % | 126.7 % | **103.6 %** (chosen for 7) |
| 5 generated companies, 90 days (125 products) | 35.4 % | 33.2 % | **32.3 %** | 35.7 % (chosen for 35) |
| 5 generated companies, 180 days (125 products) | 42.0 % | 41.5 % | 39.1 % | **38.9 %** (chosen for 31) |

The demo company's WAPE is high for every model: its sales are few and irregular over 28 days.

The ML model is not always better: with 90 days of history Croston-SBA and smoothing are slightly better on
generated data; with 180 days it has the best mean. This is why the choice is made per product on its own backtest rather than imposed.

## Endpoints

- `GET /api/ai/replenishment/`: one row per active product (stock, demand, days of stock, lead time and its source,
  safety stock, reorder point, suggested quantity and value, supplier, model and WAPE, reason codes) plus a summary.
  Sorted by risk, then days of stock.
- `GET /api/ai/forecast/<product_id>/?horizon_days=28` (7–90): daily history, forecast with an 80 % band,
  the WAPE of every model, and the evidence (active days, total demand, holdout length).
- Both responses include `ml_model`: whether it is available, the number of products and samples it was trained
  on, and its feature importances (shown on the AI insights page).

## Tests

`python manage.py test ai`: models on synthetic series with a known answer (weekday pattern, intermittent demand,
demand step), the reorder formulas, the event handlers (only sales movements count, purchase lifecycle, lead time,
Inbox de-duplication), tenant isolation and permissions of the API. `ai/test_ml.py`: no leakage from the holdout
into training, scale-free features, accuracy on a known series, too few products → no model, cache, selection.
