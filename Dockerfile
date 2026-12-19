FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir . && mkdir -p /app/data
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "enterprise_kb.api:app", "--host", "0.0.0.0", "--port", "8000"]
