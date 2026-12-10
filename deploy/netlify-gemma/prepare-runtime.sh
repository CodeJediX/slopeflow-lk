#!/usr/bin/env sh
set -eu

output="${1:?Pass the destination runtime directory}"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
root="$work/alpine"
mini="$work/alpine.tar.gz"
mirror=https://dl-cdn.alpinelinux.org/alpine/v3.24
checksum=cdaa38cb8de3537967ee5b6c9b6cd00cc962da2b018e6eea48696bb274923012

if [ -n "${GEMMA_ALPINE_ARCHIVE:-}" ]; then
    cp -- "$GEMMA_ALPINE_ARCHIVE" "$mini"
else
    curl --fail --silent --show-error --location --retry 2 \
        "$mirror/releases/x86_64/alpine-minirootfs-3.24.4-x86_64.tar.gz" -o "$mini"
fi
printf '%s  %s\n' "$checksum" "$mini" | sha256sum --check --status
mkdir "$root"
tar --no-same-owner -xzf "$mini" -C "$root"
printf '%s\n' "$mirror/main" "$mirror/community" > "$root/etc/apk/repositories"

loader="$root/lib/ld-musl-x86_64.so.1"
SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    "$loader" --library-path "$root/lib:$root/usr/lib" "$root/sbin/apk" \
    --root "$root" --no-cache --no-scripts add --usermode \
    llama-server=0.0.9564-r0 llama.cpp-cpu=0.0.9564-r0

mkdir -p -- "$output"
cp -L -- "$loader" "$root/usr/bin/llama-server" "$output/"
find "$root/lib" "$root/usr/lib" \( -type f -o -type l \) -name '*.so*' \
    -exec cp -L -- '{}' "$output/" \;
LD_LIBRARY_PATH="$output" "$output/ld-musl-x86_64.so.1" \
    --library-path "$output" "$output/llama-server" --version
