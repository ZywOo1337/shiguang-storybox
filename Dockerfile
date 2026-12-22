FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src src
COPY web web
COPY tools tools
ENV PYTHONPATH=/app/src
ENV XINGYA_DATA_DIR=/app/data
EXPOSE 8765
CMD ["sh", "-c", "python -m xingya.bootstrap && uvicorn xingya.app:app --app-dir src --host 0.0.0.0 --port 8765"]
