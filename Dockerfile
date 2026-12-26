
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
COPY --chmod=755 . /app/
WORKDIR /app
RUN --mount=type=secret,id=certs,target=/etc/ssl/certs/ca-certificates.crt pip install --cert /etc/ssl/certs/ca-certificates.crt --no-cache-dir -r requirements.txt && pip check
USER 10001:10001
ENV RESOLVE_DB=/tmp/resolve.db
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=4 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=4)"]
CMD ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","8000"]
