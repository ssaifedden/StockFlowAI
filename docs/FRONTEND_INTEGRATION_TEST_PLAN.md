# Frontend integration test plan

This checklist validates the React frontend against the local Django REST API. Run it with a non-production company account and test data.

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
3. Refresh the page. The frontend should validate the stored token through `GET /api/auth/protected/`.
4. Sign out and confirm the app returns to `/login`.
5. Try an incorrect password and confirm a readable error appears without entering the workspace.

Expected endpoints:
- `POST /api/auth/login/`
- `GET /api/auth/protected/`
- `POST /api/auth/logout/`

## 3. Product catalogue test

The Products page uses the existing company-scoped catalogue endpoints.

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

## 4. Browser network checks

In DevTools > Network:
- API requests should use the same-origin `/api` path in local development.
- Authenticated requests should include `Authorization: Token <token>`.
- A successful read should return HTTP 200.
- A successful create should return HTTP 201.
- Validation failures should return HTTP 400.
- Permission failures should return HTTP 403.
- Invalid/expired tokens should return HTTP 401 and clear the local session.

## 5. Current scope

The Products page is connected to live catalogue endpoints. Other dashboard metrics and ERP modules remain staged for subsequent integration; do not use the dashboard preview figures as business data.
