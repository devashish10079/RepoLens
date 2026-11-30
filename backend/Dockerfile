FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 10001 --create-home repolens \
    && mkdir -p /data && chown repolens:repolens /data
COPY repolens ./repolens
USER repolens
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn repolens.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
