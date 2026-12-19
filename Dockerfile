# The WhatsApp bridge's packages are installed in a Node image, then only Node and those packages are copied over.
FROM node:22-slim AS bridge
WORKDIR /whatsapp
COPY whatsapp/package.json whatsapp/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund

FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/Ultraviolet01/Lucie"
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home luice
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY --from=bridge /usr/local/bin/node /usr/local/bin/node
COPY --from=bridge /whatsapp/node_modules ./whatsapp/node_modules
COPY whatsapp/package.json whatsapp/bridge.mjs ./whatsapp/
COPY luice ./luice
RUN mkdir /data && chown luice /data
USER luice
ENV LUICE_DB_PATH=/data/luice.db
VOLUME /data
CMD ["python", "-m", "luice"]
