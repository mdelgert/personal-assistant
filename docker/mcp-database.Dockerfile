# The database servers of the MCP demo kit, for compose.mcp-demo.yaml and compose.mcp-app-data.yaml. Never published,
# and not part of the app.
FROM python:3.14-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193 AS copier
COPY database/app_data.py database/demo.sql /
RUN install -d -o 1000 -g 1000 /copy
USER 1000:1000

FROM copier AS demo
RUN python /app_data.py /demo.sql /copy/app.db && rm -r /copy/app

FROM bytebase/dbhub:2.9.0@sha256:499a621f816a5aa97a2fdb1047588ddfd8427fc330a004c935a4f203c82099e1 AS server
# Not in /copy: Docker would fill a new volume there with it, and made-up data would pass for the app's own.
COPY --from=demo /copy /demo
COPY database/dbhub.toml /config/
USER 1000:1000
