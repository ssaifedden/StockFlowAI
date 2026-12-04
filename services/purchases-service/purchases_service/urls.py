from django.urls import include,path
from purchases.views import HealthView
urlpatterns=[path('health/',HealthView.as_view()),path('api/purchases/',include('purchases.urls'))]
