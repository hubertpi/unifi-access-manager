FROM python:3.13-alpine
WORKDIR /app
COPY config.yaml access.py server.py index.html app.js ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
