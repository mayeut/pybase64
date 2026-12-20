#!/bin/sh

set -exu

UNZIP_DIR=$(mktemp -d)
trap 'rm -rf "${UNZIP_DIR}"' EXIT
unzip -d "${UNZIP_DIR}" "${1}"

EXTENSION="$(find "${UNZIP_DIR}" -type f -name '*.so')"
otool -hv "${EXTENSION}" | grep DYLIB
otool -l "${EXTENSION}" | grep LC_ID_DYLIB
vtool -show-build "${EXTENSION}" | grep IOS
