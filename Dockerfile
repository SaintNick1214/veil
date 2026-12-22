# syntax=docker/dockerfile:1
# Build only the selected target. No credentials or media are build inputs.
FROM node@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070 AS web-deps
RUN --mount=type=bind,source=package.json,target=/src/package.json \
    --mount=type=bind,source=package-lock.json,target=/src/package-lock.json \
    --mount=type=secret,id=registry_ca \
    if [ -s /run/secrets/registry_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/registry_ca; fi; \
    cd /src && npm ci --ignore-scripts --no-audit --no-fund

FROM python@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS web-build
COPY LICENSE COVERED.txt THIRD_PARTY.md /src/
ARG STORAGE_ORIGIN=
ARG WATCH_MUX=0
ARG VEIL_ISSUER=
RUN --mount=type=bind,source=viewer,target=/src/viewer \
    --mount=type=bind,source=static,target=/src/static \
    --mount=type=bind,from=web-deps,source=/src/node_modules,target=/src/node_modules \
    set -eu; set --; \
    if [ -n "$STORAGE_ORIGIN" ]; then set -- "$@" --storage-origin "$STORAGE_ORIGIN"; fi; \
    if [ -n "$VEIL_ISSUER" ]; then set -- "$@" --issuer "$VEIL_ISSUER"; fi; \
    case "$WATCH_MUX" in 1) set -- "$@" --mux;; 0) :;; *) exit 2;; esac; \
    python /src/viewer/build.py /watch "$@"

FROM nginxinc/nginx-unprivileged@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03 AS watch
COPY --from=web-build /watch/ /srv/watch/
COPY --chmod=0644 deploy/nginx.conf /etc/nginx/nginx.conf
USER 101:101
EXPOSE 8080
ENTRYPOINT ["nginx"]
CMD ["-g","daemon off;"]

FROM python@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS encoder
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/odrm
COPY deploy/core.txt /tmp/core.txt
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: -r /tmp/core.txt
COPY odrm/ odrm/
COPY LICENSE COVERED.txt THIRD_PARTY.md COMMERCIAL.md ./
COPY --chmod=0755 deploy/odrm /usr/local/bin/odrm
RUN ln -s odrm /usr/local/bin/veil-media && chmod -R a+rX odrm
USER 10001:10001
ENTRYPOINT ["/usr/local/bin/odrm"]
CMD ["--help"]

FROM python@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS grid-build
WORKDIR /src
RUN apt-get update && apt-get install -y --no-install-recommends g++ && rm -rf /var/lib/apt/lists/*
COPY grid/ grid/
RUN python grid/build.py

FROM encoder AS grants
USER 0
COPY deploy/grants.txt /tmp/grants.txt
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: -r /tmp/grants.txt
COPY grants/ grants/
RUN chmod -R a+rX grants
USER 10001:10001
EXPOSE 8912
ENTRYPOINT ["python","-B","-m","grants"]
CMD ["--help"]

FROM encoder AS providers
USER 0
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY destinations/requirements.txt deploy/providers.txt /tmp/
RUN python -m pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: -r /tmp/requirements.txt -r /tmp/providers.txt
COPY --from=grid-build /src/tools/odrm-grid tools/odrm-grid
COPY grid/LICENSE-OpenH264.txt grid/README.md grid/
COPY transport.py fec.py stream.py ./
COPY destinations/ destinations/
RUN chmod -R a+rX destinations tools grid transport.py fec.py stream.py
USER 10001:10001
ENTRYPOINT ["python","-B","-m","destinations"]
CMD ["--help"]

# Test local packages in clean images of the corresponding distribution.
FROM debian@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS deb-build
COPY --from=web-build /watch /watch
COPY odrm/ /src/odrm/
COPY LICENSE COVERED.txt THIRD_PARTY.md COMMERCIAL.md /src/
COPY deploy/native/ /scripts/
RUN sh /scripts/stage.sh && sh /scripts/deb.sh

FROM debian@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS apt-test
ENV DEBIAN_FRONTEND=noninteractive
COPY --from=deb-build /out/ /out/
COPY deploy/native/check.sh /check.sh
RUN apt-get update && apt-get install -y --no-install-recommends diffutils && sh /check.sh apt

FROM fedora@sha256:f01112b9a1f1d0504ad962d9adfa401425033f8ab067e0a821904ebdde5b8ca5 AS rpm-build
RUN dnf -y --setopt=install_weak_deps=False install rpm-build
COPY --from=web-build /watch /watch
COPY odrm/ /src/odrm/
COPY LICENSE COVERED.txt THIRD_PARTY.md COMMERCIAL.md /src/
COPY deploy/native/ /scripts/
RUN sh /scripts/stage.sh && rpmbuild --define '_topdir /build' -bb /scripts/odrm.spec && mkdir /out && cp /build/RPMS/noarch/odrm-*.rpm /out/

FROM fedora@sha256:f01112b9a1f1d0504ad962d9adfa401425033f8ab067e0a821904ebdde5b8ca5 AS dnf-test
COPY --from=rpm-build /out/ /out/
COPY deploy/native/check.sh /check.sh
RUN dnf -y --setopt=install_weak_deps=False install diffutils && sh /check.sh dnf

FROM scratch AS deb
COPY --from=apt-test /out/ /

FROM scratch AS rpm
COPY --from=dnf-test /out/ /

FROM scratch AS packages
COPY --from=deb / /
COPY --from=rpm / /

FROM encoder AS default
