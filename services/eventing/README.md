# Shared eventing package

This package provides a transactional Outbox (OutboxEvent), idempotent Inbox (InboxEvent), a publisher-confirm outbox worker, and a RabbitMQ topic consumer.

## Producer contract

Call enqueue_event(...) inside the same local database transaction as the business-state change. The publisher sends persistent JSON envelopes to the durable stockflow.events topic exchange and marks the outbox row published only after broker confirmation.

## Consumer contract

A consumer service configures:

- RABBITMQ_URL
- EVENT_EXCHANGE (defaults to stockflow.events)
- EVENT_QUEUE (durable queue name)
- EVENT_CONSUMER_NAME (stable inbox identity)
- EVENT_ROUTING_KEYS (topic bindings)
- EVENT_HANDLER (dotted Python import path to a function accepting (event_type, payload, envelope))

Run python manage.py consume_events. The consumer writes the inbox receipt and applies the local projection in one database transaction. Duplicate event IDs for the same consumer are acknowledged without applying the handler twice. Handler failures roll back the inbox receipt and requeue the message.

Handlers must only perform local database work. Do not call another service or perform non-transactional side effects from the handler; use a local outbox for follow-up work. Configure broker dead-lettering and bounded retry policies before production deployment: the current consumer requeues failures and is a foundation, not a complete DLQ policy.
