# Web view, graph database and model server in one container. Models are not inside:
# start.sh downloads them once to the volume at /workspace.
FROM falkordb/falkordb@sha256:581f33b16b77e4eaf07ad5c862c470d02bd53113b06aad9b8030620e730d8977 AS graph

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl libgomp1 libssl3t64 libstdc++6 libzstd1 tini zlib1g \
 && rm -rf /var/lib/apt/lists/*
COPY --from=graph /usr/local/bin/redis-server /usr/local/bin/redis-server
COPY --from=graph /var/lib/falkordb/bin/falkordb.so /opt/falkordb/falkordb.so
COPY ollama /opt/ollama
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt
COPY app /app
WORKDIR /app
ENV PATH=/opt/ollama/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 AEC_AGENT=road-demo
EXPOSE 5030
ENTRYPOINT ["tini", "--", "/app/deploy/start.sh"]
