# postgres:16-bookworm, not postgis/postgis:16-3.4.
#
# Every published postgis image for PG16 and PG17 is built FROM a *bullseye*
# postgres image, and PGDG has retired bullseye:
#
#   Err:5 http://apt.postgresql.org/pub/repos/apt bullseye-pgdg Release
#     404  Not Found
#   E: The repository '... bullseye-pgdg Release' does not have a Release file.
#
# Debian's own bullseye repositories still resolve, so the earlier
# Acquire::Check-Valid-Until workaround was addressing a different problem and
# no longer helps: the package this image needs lives in PGDG, which no longer
# publishes for this suite. PGDG does publish for bookworm and trixie.
#
# Building from the official postgres bookworm image and installing PostGIS and
# pgvector from PGDG ourselves costs one apt layer and puts the base on a suite
# that is still maintained. Revisit if docker-postgis ever publishes bookworm.
FROM postgres:16-bookworm

RUN set -eux \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-16-postgis-3 \
        postgresql-16-postgis-3-scripts \
        postgresql-16-pgvector \
    && rm -rf /var/lib/apt/lists/*

RUN echo "shared_preload_libraries = 'vector'" >> /usr/share/postgresql/postgresql.conf.sample
