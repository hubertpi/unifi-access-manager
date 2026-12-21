FROM python:3.13-alpine
RUN apk add --no-cache openssl
WORKDIR /app
COPY artwork.html artwork.js auth.py login.js config.yaml access.py server.py index.html app.js standalone.html ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
