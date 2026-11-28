#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
release_image=${1:?Usage: scripts/build-release.sh repository:tag}
revision=$(git rev-parse HEAD)
if [[ -n $(git status --porcelain) ]]; then revision="$revision-dirty"; fi
build_args=(--file Dockerfile.release --tag "$release_image" --build-arg "VCS_REF=$revision")
if [[ -n ${ICMS_BUILD_CA_FILE:-} ]]; then
  build_args+=(--secret "id=build_ca,src=$ICMS_BUILD_CA_FILE")
fi
docker build "${build_args[@]}" .
