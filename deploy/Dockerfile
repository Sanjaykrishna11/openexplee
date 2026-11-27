FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OPENEXPLEE_DATA_DIR=/app/data \
    OPENEXPLEE_HOST=0.0.0.0 \
    OPENEXPLEE_PORT=8000

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY frontend/ ./frontend/
COPY run.py ./

RUN mkdir -p /app/data

EXPOSE 8000

CMD ["python", "run.py"]
