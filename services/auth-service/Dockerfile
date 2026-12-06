FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY services/auth-service/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/auth-service/ /app/
COPY services/common/stockflow_common/ /app/stockflow_common/
COPY services/eventing/ /app/eventing/
EXPOSE 8000
CMD ["gunicorn", "--config", "python:stockflow_common.gunicorn_conf", "auth_service.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--threads", "4", "--timeout", "60"]
