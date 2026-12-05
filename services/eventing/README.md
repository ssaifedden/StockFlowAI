# Shared eventing package

This package provides a transactional Outbox (OutboxEvent), idempotent Inbox
(InboxEvent), a publisher-confirm outbox worker, a RabbitMQ topic consumer, and
shared durable SagaExecution/SagaStep persistence for service-owned orchestrators.

## Producer contract

Call enqueue_event(...) inside the same local database transaction as the
business-state change. The publisher sends persistent JSON envelopes to the
durable stockflow.events topic exchange and marks an outbox row published only
after broker confirmation.

Outbox delivery failures use bounded exponential backoff. The default policy
allows ten attempts, starting at five seconds and capped at one hour. Configure
EVENT_OUTBOX_MAX_ATTEMPTS and EVENT_OUTBOX_RETRY_BASE_SECONDS to override these
defaults. Exhausted rows are retained in event_outbox with dead_lettered_at and
last_error populated; they are not silently deleted. Operators can inspect and
replay these rows after correcting the underlying failure.

## Consumer contract

A consumer service configures RABBITMQ_URL, EVENT_EXCHANGE, EVENT_QUEUE,
EVENT_CONSUMER_NAME, EVENT_ROUTING_KEYS, and EVENT_HANDLER. EVENT_MAX_RETRY_ATTEMPTS
defaults to 5 and EVENT_RETRY_DELAY_MS defaults to 30000.

Run python manage.py consume_events. The consumer writes the inbox receipt and
applies the local projection in one database transaction. Duplicate event IDs
for the same consumer are acknowledged without applying the handler twice.
Handler failures are republished to a durable TTL retry queue and eventually to
a durable dead-letter queue. The original delivery is acknowledged only after
the retry/dead-letter publication is confirmed by RabbitMQ.

Handlers must only perform local database work. Do not call another service or
perform non-transactional side effects from a handler; use a local outbox for
follow-up work. Apply the eventing migrations independently in every service
database that installs this shared package, including migration 0002 for the
outbox retry schedule.

## Dead-letter inspection and replay

Terminally failed producer events remain queryable in the local `event_outbox`
table. Inspect the event UUID, `attempts`, `last_error`, and
`dead_lettered_at` before replaying. After correcting the broker or routing
problem, run:

```bash
python manage.py replay_outbox <event-uuid>
```

This resets the retry counter and schedules that single event for the next
outbox worker run. Replay is deliberately explicit; it does not bulk-requeue
all failed events.
