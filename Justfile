fedora_version := env("FEDORA_VERSION", "45")
image_registry := env("IMAGE_REGISTRY", "ghcr.io")
image_owner := env("IMAGE_OWNER", "local")
image_name := env("IMAGE_NAME", "fluorite")
image_tag := env("IMAGE_TAG", "latest")
require_signing_key := env("REQUIRE_SIGNING_KEY", "0")
full_image := image_registry + "/" + image_owner + "/" + image_name + ":" + image_tag

# Run host unit tests and shell syntax checks
test:
    python3 -m unittest discover -s tests -v
    bash -n build_files/*.sh

# Build the bootc OCI container image with podman
build:
    podman build \
        --build-arg FEDORA_VERSION={{fedora_version}} \
        --build-arg IMAGE_REGISTRY={{image_registry}} \
        --build-arg IMAGE_OWNER={{image_owner}} \
        --build-arg IMAGE_NAME={{image_name}} \
        --build-arg REQUIRE_SIGNING_KEY={{require_signing_key}} \
        -t {{full_image}} \
        -f Containerfile \
        .

# Lint shell scripts and validate the built bootc container image
lint:
    bash -n build_files/*.sh
    podman run --rm {{full_image}} bootc container lint

# Build a bootable installer ISO from the local container image
# Note: requires rootful podman (sudo) when mounting /var/lib/containers/storage
build-iso:
    mkdir -p output
    podman run --rm --privileged --pull=newer \
        --security-opt label=type:unconfined_t \
        -v ./disk_config/iso.toml:/config.toml:ro \
        -v ./output:/output \
        -v /var/lib/containers/storage:/var/lib/containers/storage \
        quay.io/centos-bootc/bootc-image-builder:latest \
        --type anaconda-iso \
        --config /config.toml \
        --rootfs ext4 \
        {{full_image}}
