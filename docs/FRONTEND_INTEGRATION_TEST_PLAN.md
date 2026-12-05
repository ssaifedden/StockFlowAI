# Frontend integration test plan

This checklist validates the React frontend against the extracted StockFlowAI microservices through the API Gateway. Use a non-production company account and isolated test data. The gateway deliberately retains a legacy `/api/` fallback for routes not yet extracted; the core ERP paths below must resolve to their owning services.

## 1. Start the services

Terminal 1, from the repository root:

```powershell
python manage.py runserver 127.0.0.1:8000
```

Terminal 2:

```powershell
cd frontend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm install
npm run dev
```

Open http://localhost:5173/login.

The Vite development proxy forwards `/api/*` to Django at `http://127.0.0.1:8000`. Keep `VITE_API_BASE_URL=/api` for this local setup.

## 2. Authentication smoke test

1. Open the login page and sign in with an existing active user.
2. Confirm the browser navigates to the workspace.
3. Refresh the page. The frontend should validate the stored token through `GET /api/auth/me/`.
4. Sign out and confirm the app returns to `/login`.
5. Try an incorrect password and confirm a readable error appears without entering the workspace.

Expected endpoints:
- `POST /api/auth/login/`
- `GET /api/auth/me/`
- `POST /api/auth/logout/`

## 3. Product catalogue test

The Products page uses the company-scoped Catalog Service through the gateway.

1. Navigate to Products.
2. Confirm products and active categories load.
3. Create a product using an existing active category.
4. Confirm the new product appears in the list and the total/active counts update.
5. Search by product name and SKU; test category and status filters.
6. Edit the product and confirm the changed values persist after refresh.
7. Archive the product. Confirm it moves out of the Active filter and appears under Archived.
8. Attempt a duplicate SKU and confirm the backend validation message is shown.
9. Attempt to create/edit as a user without `MANAGE_PRODUCTS`; the UI should show the backend 403 response and must not treat the operation as successful.

Expected endpoints:
- `GET /api/catalog/categories/`
- `GET /api/catalog/products/`
- `POST /api/catalog/products/`
- `PATCH /api/catalog/products/{id}/`
- `DELETE /api/catalog/products/{id}/` (backend performs a soft archive)

## 4. Inventory and warehouse test

1. Open Warehouses and create a warehouse with a name and optional address.
2. Set it as the default warehouse if the company does not already have an active default.
3. Edit the warehouse and confirm changes persist after refresh.
4. Open Inventory and confirm stock balances, low-stock balances, and recent movements load.
5. Record a stock-in movement for an active product and warehouse. Confirm a new balance and IN movement appear.
6. Record a stock-out movement for the same product. Confirm the quantity decreases.
7. Attempt to stock out more than the available quantity and confirm the backend rejects it without making the balance negative.
8. Filter balances by warehouse, search by product/SKU, and toggle low-stock-only.
9. Archive a warehouse and confirm it disappears from the active warehouse list while historical records remain.

Expected endpoints:
- `GET /api/inventory/warehouses/`
- `POST /api/inventory/warehouses/`
- `PATCH /api/inventory/warehouses/{id}/`
- `DELETE /api/inventory/warehouses/{id}/` (backend deactivates the warehouse)
- `GET /api/inventory/stock-balances/`
- `GET /api/inventory/low-stock/`
- `GET /api/inventory/stock-movements/`
- `POST /api/inventory/stock-in/`
- `POST /api/inventory/stock-out/`

## 5. Customers and suppliers test

1. Open Customers and confirm the paginated company customer directory loads.
2. Create a customer with a name, email/phone, ICE, and a non-negative credit limit.
3. Search by name, email, and phone; test Previous/Next pagination when there are more than ten records.
4. Edit the customer and confirm the changes persist after refresh.
5. Archive the customer and confirm it is removed from the active directory while historical references remain.
6. Open Suppliers and repeat the create, search, edit, and archive checks.
7. Set a supplier lead time to zero and to a positive whole number; confirm negative or fractional values are rejected by the UI/API.
8. Test with a user lacking `MANAGE_CUSTOMERS` or `MANAGE_SUPPLIERS`; the backend 403 response must be displayed.

Expected endpoints:
- `GET/POST /api/crm/customers/`
- `GET/PATCH/DELETE /api/crm/customers/{id}/` (DELETE soft-deactivates)
- `GET/POST /api/crm/suppliers/`
- `GET/PATCH/DELETE /api/crm/suppliers/{id}/` (DELETE soft-deactivates)

## 6. Sales orders, invoices and payments test

1. Open Sales and create a draft order for an active customer with one or more active products.
2. Confirm the backend-calculated subtotal, discount, and total are displayed in the order list.
3. Confirm the order. This triggers the backend stock deduction from the company's active default warehouse; verify the resulting inventory balance and movement.
4. Issue an invoice from the confirmed order and confirm it appears in Invoices & Payments.
5. Download the invoice PDF and inspect the French A4 layout: seller/customer blocks, invoice number and dates, product lines, HT/discount/TVA/TTC totals, payment balance, and footer.
6. Confirm seller name, address, phone, email, and ICE are populated from the company's profile. Optional IF/RC/TP, bank details, and payment terms can be configured with the `INVOICE_ISSUER_IF`, `INVOICE_ISSUER_RC`, `INVOICE_ISSUER_TP`, `INVOICE_BANK_DETAILS`, and `INVOICE_PAYMENT_TERMS` Django settings (environment variables with the same names).
7. Confirm the PDF shows the persisted `tax_total`; it must not invent a TVA rate. The current invoice data model does not store a TVA rate or calculate VAT, so a non-zero TVA requires a separate tax-calculation/data-model change.

8. Record a partial payment using a supported method (cash, bank transfer, card, cheque, or other); verify amount paid and outstanding balance update.
9. Record the remaining balance and verify the invoice moves to PAID.
10. Attempt a payment larger than the outstanding balance and confirm the backend rejects it.
11. Void only an unpaid ISSUED invoice with a reason; confirm the invoice remains in history with VOID status.
12. Attempt to cancel a confirmed order with a non-void invoice; confirm the backend prevents the invalid lifecycle transition.

Expected endpoints:
- `GET/POST /api/sales/orders/`
- `POST /api/sales/orders/{id}/confirm/`
- `POST /api/sales/orders/{id}/cancel/`
- `POST /api/sales/orders/{id}/invoice/`
- `GET /api/sales/invoices/`
- `GET /api/sales/invoices/{id}/pdf/`
- `POST /api/sales/invoices/{id}/payments/`
- `POST /api/sales/invoices/{id}/void/`

## 7. Purchase orders and goods receipt test

1. Open Purchases and create a draft purchase order for an active supplier with one or more active products.
2. Confirm the backend-calculated subtotal, discount, and total.
3. Submit the order, then approve it with a user who has the `APPROVE_PURCHASES` permission.
4. Receive a partial delivery into an active warehouse; use the purchase-order line IDs and quantities shown in the receiving form.
5. Confirm the receipt creates inventory stock-in movements and updates received quantities.
6. Receive the remaining quantities and confirm the order moves to RECEIVED.
7. Attempt to receive more than the outstanding quantity and confirm the backend rejects it.
8. Retry a receipt after a simulated network interruption; the UI should reuse the same idempotency key while the receipt modal remains open.
9. Confirm an order with no receipts can be cancelled, while received orders cannot be cancelled.

Expected endpoints:
- `GET/POST /api/purchases/orders/`
- `GET/PATCH/DELETE /api/purchases/orders/{id}/`
- `POST /api/purchases/orders/{id}/submit/`
- `POST /api/purchases/orders/{id}/approve/`
- `POST /api/purchases/orders/{id}/cancel/`
- `POST /api/purchases/orders/{id}/receive/`

## 8. Live dashboard test

1. Open Overview using an account with the report permissions required by the dashboard endpoint.
2. Confirm invoiced revenue, payments collected, outstanding receivables, tracked stock units, and low-stock lines match the Django reports API.
3. Confirm the daily revenue chart uses the sales trends endpoint and displays an empty state when no invoices exist.
4. Confirm procurement counts and active warehouse count match the reports API.
5. Use Refresh dashboard and verify the requests are re-fetched.
6. Sign in as a user without the full dashboard report permission set and confirm the page displays a clear unavailable message instead of fake figures.

Expected endpoints:
- `GET /api/reports/dashboard/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD`
- `GET /api/reports/sales/trends/?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD&period=day`

## 9. Document Center smoke test

1. Sign in with a user granted `VIEW_DOCUMENTS` and `MANAGE_DOCUMENTS`.
2. Open Documents and confirm the company-scoped list loads.
3. Upload a small valid PDF, PNG, or JPEG under the configured 20 MB limit; confirm metadata appears.
4. Attempt a renamed file with an unsupported signature and confirm the API rejects it.
5. Upload the same file again and confirm the duplicate is rejected without creating a second record.
6. Download the original and compare it with the uploaded file.
7. Archive the document and confirm it no longer appears in the active inbox.
8. Sign in as a user without document permissions and verify reads/writes return 403 as appropriate.
9. Confirm a user from another company cannot list, retrieve, download, or archive the document.
10. If exercising extraction endpoints, confirm the current mock provider produces proposal/review records only; it must not create purchase orders, invoices, or stock movements.

Expected endpoints:
- `GET/POST /api/documents/`
- `GET /api/documents/{document_id}/`
- `GET /api/documents/{document_id}/download/`
- `POST /api/documents/{document_id}/archive/`
- `POST /api/documents/{document_id}/process/`
- `GET /api/documents/{document_id}/extractions/latest/`
- `POST /api/documents/{document_id}/extractions/{extraction_id}/fields/{field_id}/review/`

## 10. Browser network checks

In DevTools > Network:
- API requests should use the same-origin `/api` path in local development.
- Authenticated requests should include `Authorization: Token <token>`.
- A successful read should return HTTP 200.
- A successful create should return HTTP 201.
- Validation failures should return HTTP 400.
- Permission failures should return HTTP 403.
- Invalid/expired tokens should return HTTP 401 and clear the local session.

## 11. Current scope and validation status

The frontend repository now contains connected workspace pages for Catalog, Inventory and stock operations, CRM, Sales, Purchases and supplier returns, Reporting, and the Document Center. This describes implemented code paths, not completed end-to-end verification. Run the relevant sections above against the current integration branch and record observed results before treating any workflow as release-ready.
