FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-fra tesseract-ocr-ara \
    && rm -rf /var/lib/apt/lists/*
COPY services/document-service/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY services/document-service/ /app/
COPY services/common/stockflow_common/ /app/stockflow_common/
COPY services/eventing/ /app/eventing/
EXPOSE 8000
CMD ["gunicorn", "--config", "python:stockflow_common.gunicorn_conf", "document_service.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60"]
