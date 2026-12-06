# The hosted version: visitors paste their own API key, nothing is shared between them.
# Not for running on your own computer; for that, see the README ("Run it").
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 oh
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir /data && chown oh /data

USER oh
ENV HOST=0.0.0.0 PORT=8787 DATA_DIR=/data \
    OH_HOSTED=1 OH_BASE_PATH=/open-higgsfield
VOLUME /data
EXPOSE 8787
CMD ["python", "app.py"]
