FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/Ultraviolet01/Luice"
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home luice
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY luice ./luice
RUN mkdir /data && chown luice /data
USER luice
ENV LUICE_DB_PATH=/data/luice.db
VOLUME /data
CMD ["python", "-m", "luice"]
