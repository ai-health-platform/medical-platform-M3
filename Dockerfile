ARG PYTHON_BASE=python:3.12-slim
FROM ${PYTHON_BASE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --timeout 120 --retries 5 --no-cache-dir -r requirements.txt && useradd --create-home webuser
COPY . .
RUN DJANGO_DEBUG=1 python manage.py collectstatic --noinput && mkdir -p /app/var && chown webuser /app/var
# Comptes et sessions : à monter sur un volume pour survivre à une recréation.
ENV M3_DB_PATH=/app/var/db.sqlite3
VOLUME ["/app/var"]
USER webuser
EXPOSE 8003
ENTRYPOINT ["sh","/app/docker-entrypoint.sh"]
HEALTHCHECK --interval=10s --timeout=4s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8003/api/v1/health',timeout=3)"
CMD ["gunicorn","config.wsgi:application","-b","0.0.0.0:8003","--workers","2","--timeout","42"]
