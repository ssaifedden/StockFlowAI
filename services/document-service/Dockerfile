FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY services/document-service/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY services/document-service/ /app/
EXPOSE 8000
CMD ["gunicorn", "document_service.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60"]
