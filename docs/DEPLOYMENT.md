# Deploying StockFlowAI (microservices)

How to run the stack on one Linux server with Docker Compose, which is the size that fits a PFA
demo or a small company. **Status:** it was tested locally with Docker Desktop, but not on a
public server. Treat the checklist in section 6 as work that still has to be done before real use.

## 1. What runs

| Part | Containers | Exposed |
|---|---|---|
| Gateway (nginx) | `api-gateway` | the only public entry, `:80` inside, `${GATEWAY_PORT}` on the host |
| 10 services | `auth`, `catalog`, `crm`, `inventory`, `sales`, `purchases`, `reporting`, `documents`, `audit`, `ai` (`*-service`) | Docker network only |
| Workers | outbox publishers, event consumers, saga reconcilers, OCR worker, `alert-digest-worker` | none |
| Data | 10 PostgreSQL 16 databases (`*-db`), RabbitMQ, document storage volume | none (RabbitMQ console on 127.0.0.1) |
| Optional | Prometheus, Grafana (`docker-compose.monitoring.yml`), Mailpit (local mail catcher) | 127.0.0.1 only |

The frontend is a static build (`frontend/dist`) and has no server of its own.

## 2. Server

- Linux x86-64. Size: 4 vCPU, 8 GB RAM, 40 GB SSD. About 40 containers run, and OCR (Tesseract) is CPU-heavy while it runs.
- Docker Engine 24+ with the Compose plugin.
- A domain name, for example `erp.example.ma`, pointing at the server. Open only ports 80 and 443 in the firewall.

## 3. First installation

```bash
git clone <repository> stockflowai && cd stockflowai
cp .env.example .env
```

Fill in `.env`:

- **Generate every secret:** each `*_PASSWORD`, `*_SECRET_KEY` and `AUTH_SERVICE_SHARED_SECRET`, for example with `openssl rand -base64 36`. Each value must be different. On Windows, `scripts/prepare-microservices-env.ps1` does this for you.
- **E-mail:** point `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `EMAIL_USE_TLS=true` to a real SMTP relay. Delete the `mailpit` service, or ignore it.
- **Public URL:** set `APP_BASE_URL=https://erp.example.ma`. The links in alert e-mails use it.
- **Gateway port:** set `GATEWAY_PORT=8080`. The TLS proxy below is the public entry, so the gateway port must not be reachable from outside.
- **Grafana:** set `GRAFANA_ADMIN_PASSWORD` if you use monitoring.

Start the stack:

```bash
docker compose --env-file .env -f infra/docker-compose.microservices.yml up -d --build --wait
# optional monitoring
docker compose --env-file .env -f infra/docker-compose.microservices.yml -f infra/docker-compose.monitoring.yml up -d --wait
```

Each service applies its own migrations when it starts. To create the first company and its admin,
run `seed_demo_company` for a demo, or use the Auth admin commands for a real customer.

Build the frontend:

```bash
cd frontend && npm ci && npm run build      # produces frontend/dist
```

## 4. HTTPS in front of the gateway

Put a TLS reverse proxy on the host. It serves the frontend and forwards `/api/` to the gateway.
Here is the configuration for Caddy, which also obtains and renews the certificate:

```caddyfile
erp.example.ma {
    encode gzip
    handle /api/* {
        reverse_proxy 127.0.0.1:8080
    }
    handle {
        root * /srv/stockflowai/frontend/dist
        try_files {path} /index.html
        file_server
    }
}
```

nginx with certbot works the same way: one `location /api/` block with `proxy_pass` to the gateway, and one `try_files $uri /index.html` block for the frontend.

The gateway already returns 404 for every `/internal/` route and for `/metrics`, so those stay on the Docker network.

## 5. Day-to-day operations

| Task | How |
|---|---|
| Update | `git pull`, then `up -d --build --wait`. Migrations run when the services start. Rebuild `frontend/dist` too. |
| Logs | `docker compose ... logs -f --tail=200 <service>` |
| Health | `GET /api/<service>/health/` through the gateway (it checks the database). The Grafana dashboard shows errors, latency, outbox backlog and failed sagas. |
| Alerts | Users see alerts in the app (bell icon). Each company's ADMIN and MANAGER users receive an e-mail digest when something new appears, plus a daily reminder (`ALERT_DIGEST_INTERVAL_SECONDS`). See `docs/ALERTS_API.md`. |
| Failed saga | It appears as an alert, and in Grafana as "Saga status". Look at `last_error`, fix the cause, then let the reconciler retry. A FAILED saga needs a person's decision. |
| Backups | One `pg_dump` per database, every night, copied off the server. Also back up the `documents-private-data` volume, which holds the uploaded files. |

Backup example (run from cron):

```bash
for db in auth catalog crm inventory sales purchases reporting documents audit ai; do
  docker compose --env-file .env -f infra/docker-compose.microservices.yml exec -T ${db}-db \
    sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > backup/${db}-$(date +%F).dump
done
```

To restore one database: stop its service and workers, `pg_restore --clean` into its database, then start them again.
The other services keep running. If the restored database is older than the others, replay the
events it missed from Reporting (`/api/reports/internal/facts/`), or accept the gap.

## 6. Before real use: checklist (not done yet)

- [ ] **Django settings behind HTTPS:**
  - `SECURE_PROXY_SSL_HEADER`
  - `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE`
  - HSTS
  - `DJANGO_ALLOWED_HOSTS` limited to the service names

  The services do not set these from the environment yet.
- [ ] **PostgreSQL roles:** each service should connect with a role that can reach only its own database. Today every database has a single owner user.
- [ ] **Backups:** a restore drill, done once and timed.
- [ ] **Load test:** k6 or Locust on the sales flow, to size gunicorn workers. Each service runs 3 today.
- [ ] **Log retention:** a Docker `max-size` setting or a log shipper.
- [ ] **Uploaded documents:** a file size limit and an antivirus scan, if documents come from outside the company.
- [ ] **Login:** rate limits on login are set (5 per minute). Account lockout and two-factor sign-in for admins are not implemented.

## 7. Scaling later

Every service is stateless apart from its own database, so a busy service can run several
replicas behind the gateway. The token cache is per process, so it needs no change. Two parts need
more thought before that:

- **Workers:** outbox publishers can run in several copies, because they claim rows with `SELECT … FOR UPDATE SKIP LOCKED`. Saga steps lock their saga row, and every stock call carries an idempotency key. Even so, test two reconcilers side by side before relying on it.
- **RabbitMQ consumers:** these can also run in several copies. The inbox de-duplicates messages, but events may then be processed out of order.

Moving from Compose to Kubernetes is outside the scope of the PFA.
