from datetime import timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from eventing.models import OutboxEvent
from eventing.publisher import publish_pending


@override_settings(
    RABBITMQ_URL="amqp://guest:guest@localhost:5672/%2F",
    EVENT_EXCHANGE="stockflow.events",
)
class OutboxPublisherTests(TestCase):
    def setUp(self):
        self.event = OutboxEvent.objects.create(
            aggregate_type="SalesOrder",
            aggregate_id="123",
            event_type="sales.order.confirmed",
            payload={"company_id": 41, "order_id": 123},
        )
        self.connection = MagicMock()
        self.connection.is_open = True
        self.channel = self.connection.channel.return_value

    @patch("eventing.publisher.pika.BlockingConnection")
    def test_successful_publish_marks_event_published(self, connect):
        connect.return_value = self.connection
        self.channel.basic_publish.return_value = True

        published = publish_pending()

        self.assertEqual(published, 1)
        self.event.refresh_from_db()
        self.assertIsNotNone(self.event.published_at)
        self.assertIsNone(self.event.next_attempt_at)
        self.assertEqual(self.event.attempts, 0)
        self.channel.basic_publish.assert_called_once()
        self.connection.close.assert_called_once()

    @patch("eventing.publisher.pika.BlockingConnection")
    @override_settings(EVENT_OUTBOX_MAX_ATTEMPTS=3, EVENT_OUTBOX_RETRY_BASE_SECONDS=4)
    def test_failed_publish_schedules_bounded_exponential_retry(self, connect):
        connect.return_value = self.connection
        self.channel.basic_publish.side_effect = RuntimeError("broker unavailable")

        before = timezone.now()
        self.assertEqual(publish_pending(), 0)

        self.event.refresh_from_db()
        self.assertEqual(self.event.attempts, 1)
        self.assertIn("broker unavailable", self.event.last_error)
        self.assertGreaterEqual(self.event.next_attempt_at, before + timedelta(seconds=3))
        self.assertLessEqual(self.event.next_attempt_at, timezone.now() + timedelta(seconds=5))
        self.assertIsNone(self.event.dead_lettered_at)

    @patch("eventing.publisher.pika.BlockingConnection")
    @override_settings(EVENT_OUTBOX_MAX_ATTEMPTS=2, EVENT_OUTBOX_RETRY_BASE_SECONDS=2)
    def test_exhausted_event_is_dead_lettered_and_not_republished(self, connect):
        connect.return_value = self.connection
        self.channel.basic_publish.side_effect = RuntimeError("broker unavailable")

        publish_pending()
        self.event.refresh_from_db()
        self.event.next_attempt_at = timezone.now() - timedelta(seconds=1)
        self.event.save(update_fields=["next_attempt_at"])

        publish_pending()
        self.event.refresh_from_db()
        self.assertEqual(self.event.attempts, 2)
        self.assertIsNotNone(self.event.dead_lettered_at)
        self.assertIsNone(self.event.next_attempt_at)

        self.channel.basic_publish.reset_mock()
        self.assertEqual(publish_pending(), 0)
        self.channel.basic_publish.assert_not_called()

    @patch("eventing.publisher.pika.BlockingConnection")
    @override_settings(EVENT_OUTBOX_MAX_ATTEMPTS=1)
    def test_replay_command_requeues_dead_lettered_event(self, connect):
        connect.return_value = self.connection
        self.channel.basic_publish.side_effect = RuntimeError("broker unavailable")
        publish_pending()
        self.event.refresh_from_db()
        self.assertIsNotNone(self.event.dead_lettered_at)

        call_command("replay_outbox", str(self.event.event_id))

        self.event.refresh_from_db()
        self.assertEqual(self.event.attempts, 0)
        self.assertIsNone(self.event.dead_lettered_at)
        self.assertIsNone(self.event.published_at)
        self.assertIsNotNone(self.event.next_attempt_at)
