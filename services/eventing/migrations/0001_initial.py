import uuid
from django.db import migrations,models
class Migration(migrations.Migration):
 initial=True
 dependencies=[]
 operations=[
  migrations.CreateModel(name='OutboxEvent',fields=[
   ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
   ('event_id',models.UUIDField(default=uuid.uuid4,editable=False,unique=True)),
   ('aggregate_type',models.CharField(max_length=100)),('aggregate_id',models.CharField(max_length=100)),
   ('event_type',models.CharField(max_length=160)),('payload',models.JSONField(default=dict)),
   ('occurred_at',models.DateTimeField(auto_now_add=True)),('published_at',models.DateTimeField(blank=True,null=True)),
   ('attempts',models.PositiveIntegerField(default=0)),('last_error',models.TextField(blank=True)),
  ],options={'db_table':'event_outbox','ordering':['occurred_at']}),
  migrations.CreateModel(name='InboxEvent',fields=[
   ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
   ('event_id',models.UUIDField()),('consumer',models.CharField(max_length=120)),('event_type',models.CharField(max_length=160)),
   ('payload',models.JSONField(default=dict)),('received_at',models.DateTimeField(auto_now_add=True)),
   ('processed_at',models.DateTimeField(blank=True,null=True)),('error',models.TextField(blank=True)),
  ],options={'db_table':'event_inbox'}),
  migrations.AddIndex(model_name='outboxevent',index=models.Index(fields=['published_at','occurred_at'],name='outbox_publish_idx')),
  migrations.AddConstraint(model_name='inboxevent',constraint=models.UniqueConstraint(fields=('event_id','consumer'),name='unique_inbox_event_consumer')),
  migrations.AddIndex(model_name='inboxevent',index=models.Index(fields=['consumer','processed_at'],name='inbox_consumer_idx')),
 ]
