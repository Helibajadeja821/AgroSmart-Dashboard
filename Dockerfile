FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app
COPY server/requirements.txt /app/server/requirements.txt
RUN pip install --no-cache-dir -r /app/server/requirements.txt && useradd --create-home --shell /usr/sbin/nologin appuser && mkdir -p /app/data && chown -R appuser:appuser /app
COPY --chown=appuser:appuser server /app/server
COPY --chown=appuser:appuser config /app/config
COPY --chown=appuser:appuser public /app/public
COPY --chown=appuser:appuser scripts /app/scripts
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT','8000') + '/api/health', timeout=3)"
CMD ["sh", "-c", "exec uvicorn server.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
