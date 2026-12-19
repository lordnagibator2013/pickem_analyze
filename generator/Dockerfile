FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=60 --retries 8 -r requirements.txt
COPY main.py seasonality.py delivery.py ./
CMD ["python", "main.py"]
