import time
from django.core.management.base import BaseCommand
from eventing.publisher import publish_pending
class Command(BaseCommand):
 help='Publish transactional outbox events to RabbitMQ.'
 def add_arguments(self,parser):
  parser.add_argument('--loop',action='store_true')
  parser.add_argument('--interval',type=float,default=2.0)
 def handle(self,*args,**opts):
  while True:
   count=publish_pending()
   if count:self.stdout.write(f'Published {count} outbox event(s).')
   if not opts['loop']:break
   time.sleep(max(.25,opts['interval']))
