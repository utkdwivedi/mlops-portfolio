FROM localhost:15050/oscillator:1.2.0
ARG REVISION
ENV RELEASE=$REVISION SCOPE=canary
COPY probe.py .
CMD ["python","-m","uvicorn","probe:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
