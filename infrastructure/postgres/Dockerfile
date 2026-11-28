FROM postgres:17-bookworm
COPY --chmod=0444 infrastructure/postgres/init.sql /docker-entrypoint-initdb.d/01-icms.sql
