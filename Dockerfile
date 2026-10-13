FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY relay.py config.py mailer.py store.py ./
# Render injects $PORT; default 8787 keeps local behavior unchanged.
EXPOSE 8787
CMD ["sh", "-c", "uvicorn relay:app --host 0.0.0.0 --port ${PORT:-8787}"]
