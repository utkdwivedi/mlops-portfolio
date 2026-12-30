FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS runtime
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt && pip check
COPY app app
COPY model model
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s CMD ["python","-c","import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=2)"]
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
FROM runtime AS test
USER 0
COPY tests tests
COPY sql sql
RUN pip install --disable-pip-version-check --no-cache-dir httpx==0.28.1 pytest==8.4.2
USER 10001:10001
CMD ["python","-m","pytest","-p","no:cacheprovider","-q","tests"]
FROM runtime AS production
