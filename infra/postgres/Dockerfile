FROM postgis/postgis:16-3.4

RUN set -eux \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-16-pgvector \
        postgresql-16-h3 \
    && rm -rf /var/lib/apt/lists/*

RUN echo "shared_preload_libraries = 'vector'" >> /usr/share/postgresql/postgresql.conf.sample
