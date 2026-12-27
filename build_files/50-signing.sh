#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=./00-common.sh
source "${SCRIPT_DIR}/00-common.sh"

IMAGE_REGISTRY="${IMAGE_REGISTRY:-ghcr.io}"
IMAGE_OWNER="${IMAGE_OWNER:-local}"
IMAGE_NAME="${IMAGE_NAME:-kinote-bigscreen}"
COSIGN_PUB_SRC="${COSIGN_PUB_SRC:-/ctx/cosign.pub}"
COSIGN_PUB_DST="${COSIGN_PUB_DST:-/etc/pki/containers/kinote-bigscreen.pub}"
POLICY_JSON="${POLICY_JSON:-/etc/containers/policy.json}"
REGISTRIES_D_FILE="${REGISTRIES_D_FILE:-/etc/containers/registries.d/kinote-bigscreen.yaml}"
REQUIRE_SIGNING_KEY="${REQUIRE_SIGNING_KEY:-0}"

IMAGE_REF="${IMAGE_REGISTRY}/${IMAGE_OWNER}/${IMAGE_NAME}"
IMAGE_REF="${IMAGE_REF,,}"

is_valid_pub_key() {
    local path="$1"
    [[ -f "${path}" ]] && grep -q -- '-----BEGIN PUBLIC KEY-----' "${path}" && grep -q -- '-----END PUBLIC KEY-----' "${path}"
}

if ! is_valid_pub_key "${COSIGN_PUB_SRC}"; then
    if [[ "${REQUIRE_SIGNING_KEY}" == "1" ]]; then
        die "Valid cosign public key required at ${COSIGN_PUB_SRC} (REQUIRE_SIGNING_KEY=1)"
    fi
    log "No valid cosign public key found at ${COSIGN_PUB_SRC}; skipping container signing policy configuration"
    exit 0
fi

command -v jq >/dev/null 2>&1 || die "jq is required to merge container signing policy"
[[ -f "${POLICY_JSON}" ]] || die "Container policy file not found: ${POLICY_JSON}"

log "Installing cosign public key to ${COSIGN_PUB_DST}"
mkdir -p "$(dirname -- "${COSIGN_PUB_DST}")"
install -m 0644 "${COSIGN_PUB_SRC}" "${COSIGN_PUB_DST}"

log "Writing registries.d sigstore attachment config to ${REGISTRIES_D_FILE}"
mkdir -p "$(dirname -- "${REGISTRIES_D_FILE}")"
cat > "${REGISTRIES_D_FILE}" <<EOF
docker:
  ${IMAGE_REF}:
    use-sigstore-attachments: true
EOF
chmod 0644 "${REGISTRIES_D_FILE}"

log "Merging sigstoreSigned policy entry for ${IMAGE_REF} into ${POLICY_JSON}"
tmp_policy="$(mktemp "${POLICY_JSON}.XXXXXX")"
trap 'rm -f "${tmp_policy}"' EXIT

jq \
    --arg ref "${IMAGE_REF}" \
    --arg key_path "${COSIGN_PUB_DST}" \
    '.transports.docker[$ref] = [{
        type: "sigstoreSigned",
        keyPath: $key_path,
        signedIdentity: { type: "matchRepository" }
    }]' \
    "${POLICY_JSON}" > "${tmp_policy}"

chmod 0644 "${tmp_policy}"
mv -f "${tmp_policy}" "${POLICY_JSON}"
trap - EXIT

log "Container signing policy configured for ${IMAGE_REF}"
