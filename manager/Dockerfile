FROM python:3.13-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends openssl openjdk-21-jdk-headless libharfbuzz0b fontconfig fonts-liberation fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY build_sdk.py ./
RUN python build_sdk.py
COPY Badge.java Zebra.java printing.py artwork.html artwork.js auth.py login.js config.yaml access.py server.py index.html app.js standalone.html ./
RUN javac -proc:none -cp lib/ZSDK_API.jar:lib/ZSDK_CARD_API.jar Badge.java Zebra.java
COPY check_render.py ./
RUN python check_render.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
