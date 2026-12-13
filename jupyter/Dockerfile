FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /workspace
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --timeout 60 --retries 8 pip==26.3.1 \
    && python -m pip install --timeout 60 --retries 8 --resume-retries 10 \
        jupyterlab==4.3.4 clickhouse-connect==1.14.0 pandas==2.2.3 matplotlib==3.10.0

EXPOSE 8888
CMD ["sh", "-c", "jupyter lab --ip=0.0.0.0 --port=8888 --no-browser --allow-root --IdentityProvider.token=\"${JUPYTER_TOKEN:?Set JUPYTER_TOKEN}\""]
