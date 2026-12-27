ARG FEDORA_VERSION=45
ARG IMAGE_REGISTRY=ghcr.io
ARG IMAGE_OWNER=local
ARG IMAGE_NAME=kinote-bigscreen
ARG REQUIRE_SIGNING_KEY=0

FROM ghcr.io/ublue-os/akmods:ogc-${FEDORA_VERSION} AS akmods
FROM ghcr.io/ublue-os/akmods-extra:ogc-${FEDORA_VERSION} AS akmods-extra
FROM ghcr.io/ublue-os/kinoite-main:${FEDORA_VERSION}

ARG FEDORA_VERSION=45
ARG IMAGE_REGISTRY=ghcr.io
ARG IMAGE_OWNER=local
ARG IMAGE_NAME=kinote-bigscreen
ARG REQUIRE_SIGNING_KEY=0

LABEL org.opencontainers.image.title="kinote-bigscreen" \
      org.opencontainers.image.description="Fedora Kinoite HTPC image with OGC kernel and KDE Plasma Bigscreen" \
      org.opencontainers.image.base.name="ghcr.io/ublue-os/kinoite-main:${FEDORA_VERSION}" \
      containers.bootc="1"

COPY system_files/ /

RUN --mount=type=bind,from=akmods,source=/,target=/tmp/akmods \
    --mount=type=bind,from=akmods-extra,source=/,target=/tmp/akmods-extra \
    --mount=type=bind,source=.,target=/ctx \
    --mount=type=bind,source=build_files,target=/tmp/build_files \
    --mount=type=cache,dst=/var/cache \
    IMAGE_REGISTRY="${IMAGE_REGISTRY}" \
    IMAGE_OWNER="${IMAGE_OWNER}" \
    IMAGE_NAME="${IMAGE_NAME}" \
    COSIGN_PUB_SRC="/ctx/cosign.pub" \
    REQUIRE_SIGNING_KEY="${REQUIRE_SIGNING_KEY}" \
    bash -euo pipefail -c ' \
        /tmp/build_files/10-kernel.sh && \
        /tmp/build_files/20-bigscreen.sh && \
        /tmp/build_files/30-codecs.sh && \
        /tmp/build_files/40-tweaks.sh && \
        /tmp/build_files/50-signing.sh \
    '

RUN rm -rf /tmp/* /var/tmp/* && \
    if command -v ostree >/dev/null 2>&1; then ostree container commit; fi && \
    bootc container lint
