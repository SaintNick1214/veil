# Build with a generated bundle as context and a pinned Alpine-based service image.
ARG BASE
FROM ${BASE}
RUN if ! command -v python3 >/dev/null; then apk add --no-cache python3; fi && python3 -I -c 'import sys; assert sys.version_info >= (3,10)'
COPY --chmod=0755 odrm-submit sonarr.sh radarr.sh sabnzbd.sh /opt/odrm-hooks/
COPY --chmod=0644 submit.pyz /opt/odrm-hooks/
COPY --chmod=0755 nzbget/odrm.sh /opt/odrm-hooks/nzbget/
COPY --chmod=0644 nzbget/manifest.json /opt/odrm-hooks/nzbget/
ENV ODRM_BIN=/opt/odrm-hooks/odrm-submit ODRM_QUEUE_CONFIG=/etc/odrm.json
