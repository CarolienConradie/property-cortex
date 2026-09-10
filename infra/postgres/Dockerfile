FROM postgis/postgis:16-3.4

# Acquire::Check-Valid-Until=false because this image is Debian bullseye, which
# is archived: its security Release file expired on 2026-09-08 and apt then
# refuses the repository outright, so the build below fails without it. Every
# PG16 postgis tag is bullseye or alpine, so there is no newer base to move to
# yet — revisit when postgis publishes a bookworm-based PG16 image.
RUN set -eux \
    && apt-get -o Acquire::Check-Valid-Until=false update \
    && apt-get install -y --no-install-recommends \
        postgresql-16-pgvector \
        postgresql-16-h3 \
    && rm -rf /var/lib/apt/lists/*

RUN echo "shared_preload_libraries = 'vector'" >> /usr/share/postgresql/postgresql.conf.sample
