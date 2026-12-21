FROM python:3.13-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends openssl openjdk-21-jdk-headless fonts-liberation fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY Badge.java Zebra.java printing.py artwork.html artwork.js auth.py login.js config.yaml access.py server.py index.html app.js standalone.html ./
RUN javac Badge.java
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
