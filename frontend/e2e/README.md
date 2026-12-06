# End-to-end tests (Playwright)

Two specs drive the real UI against every service behind the gateway.

`full-tour.spec.ts` is a whole working session:

1. ADMIN, MANAGER and EMPLOYEE each sign in, check that the menu shows exactly the pages their
   permissions allow, open each of them (no error, no failed API call, a screenshot in
   `test-results/tour/`), then sign out. The old token must then be refused (401).
2. The company sees only its own products, even when asking for other ids one by one (404).
3. The AI proposal becomes draft purchase orders; one is submitted, approved and received, and
   the stock goes up by the received quantity. Skipped when no product needs ordering.

`sales-flow.spec.ts`:

1. Sign in.
2. Create a draft sales order for a product in stock.
3. Confirm it. Sales asks Inventory to deduct the stock (saga).
4. Issue the invoice.
5. Record the full payment.
6. Wait until the dashboard (Reporting, fed by RabbitMQ events) counts the new invoice and payment.

## Run it locally

1. Start the stack and seed the demo company (see the root `README.md`). The test needs customers, products and stock.
2. Start the frontend with `npm run dev` (it serves on :5173).
3. Run the test once:

   ```bash
   npx playwright install chromium   # first time only
   npm run test:e2e
   ```

The test signs in as the MANAGER from `test-users-credentials.txt`, which `seed_demo_company` writes. You can choose another account:

- `E2E_ROLE=ADMIN` picks another account from that file.
- `E2E_EMAIL` and `E2E_PASSWORD` give the account directly.
- `E2E_CREDENTIALS_FILE` reads the accounts from another file, for example the second company:
  `E2E_CREDENTIALS_FILE=../test-users-credentials-atlas.txt npm run test:e2e`.
- `E2E_BASE_URL` points the test at another frontend.

Signing in rotates that account's token. Any open browser session for the same account is signed out.

Each run adds one order, invoice and payment to the demo data.

CI runs the same test after seeding (`.github/workflows/microservices-validation.yml`). When it fails, the trace and screenshot are uploaded as the `playwright-report` artifact.
