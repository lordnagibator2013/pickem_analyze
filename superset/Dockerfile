FROM apache/superset:4.1.1

USER root
RUN pip install --no-cache-dir --default-timeout=60 --retries 8 clickhouse-connect==0.8.18 psycopg2-binary==2.9.10
COPY superset_config.py /app/pythonpath/superset_config.py
COPY init_superset.py /app/init_superset.py
USER superset

ENV SUPERSET_CONFIG_PATH=/app/pythonpath/superset_config.py
