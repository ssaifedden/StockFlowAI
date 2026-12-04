import json,time
from django.db import transaction
from django.utils import timezone
from .models import OutboxEvent
def publish_pending(batch_size=100):
 try:
  import pika
 except ImportError as exc: raise RuntimeError("Install pika to publish outbox events.") from exc
 from django.conf import settings
 params=pika.URLParameters(settings.RABBITMQ_URL)
 connection=pika.BlockingConnection(params)
 channel=connection.channel()
 channel.exchange_declare(exchange=settings.EVENT_EXCHANGE,exchange_type='topic',durable=True)
 channel.queue_declare(queue='stockflow.events.archive',durable=True)
 channel.queue_bind(exchange=settings.EVENT_EXCHANGE,queue='stockflow.events.archive',routing_key='#')
 # Provision the reporting queue from producer startup so events are retained
 # even if the Reporting Service consumer has not started yet.
 channel.queue_declare(queue='stockflow.reporting',durable=True)
 for key in ('sales.#','purchases.#','inventory.#'):
  channel.queue_bind(exchange=settings.EVENT_EXCHANGE,queue='stockflow.reporting',routing_key=key)
 channel.confirm_delivery()
 published=0
 try:
  with transaction.atomic():
   rows=list(OutboxEvent.objects.select_for_update(skip_locked=True).filter(published_at__isnull=True).order_by('occurred_at')[:batch_size])
   for event in rows:
    body=json.dumps({'event_id':str(event.event_id),'event_type':event.event_type,'aggregate_type':event.aggregate_type,'aggregate_id':event.aggregate_id,'occurred_at':event.occurred_at.isoformat(),'payload':event.payload},default=str)
    try:
     channel.basic_publish(exchange=settings.EVENT_EXCHANGE,routing_key=event.event_type,body=body,properties=pika.BasicProperties(delivery_mode=2,content_type='application/json',message_id=str(event.event_id)),mandatory=True)
     event.published_at=timezone.now();event.last_error=''
     published+=1
    except Exception as exc:
     event.attempts+=1;event.last_error=str(exc)[:4000]
    event.save(update_fields=['published_at','attempts','last_error'])
 finally:
  connection.close()
 return published
