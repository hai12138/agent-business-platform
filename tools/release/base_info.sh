#!/bin/sh
# Prints the base descriptor of the installed release as one JSON document (abp-base-info/1), for building a
# patch without the original full bundle:  tools/release/build.sh patch <version> --base-info <file>
#
#   sudo sh base_info.sh > base-info.json          (on the server; ABP_HOME overrides the install directory)
#
# Needs only docker, sed and coreutils. It reads <install dir>/current/images.env (versions, image names, ids
# and layer fingerprints; no secrets: the secrets live in config/) and, per application image (platform, edge,
# browser-sandbox), `docker image inspect` of the installed image: its id and layer list. Nothing is changed.
# `abp base-info` prints the same document.
set -eu

die() { echo "base_info: $*" >&2; exit 1; }

if [ -n "${ABP_HOME:-}" ]; then
  home="$ABP_HOME"
elif [ -r "${ABP_HOME_RECORD:-/etc/abp/home}" ]; then
  home=$(sed -n '1p' "${ABP_HOME_RECORD:-/etc/abp/home}")
else
  home=/opt/abp
fi
env_file="$home/current/images.env"
[ -r "$env_file" ] || die "no installed release found ($env_file); set ABP_HOME"
command -v docker >/dev/null 2>&1 || die "docker is required"

get() { sed -n "s/^$1=//p" "$env_file" | sed -n '1p'; }
json_escape() { sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }

version=$(get ABP_VERSION); kind=$(get ABP_KIND); arch=$(get ABP_ARCH); base=$(get ABP_BASE_VERSION)
[ -n "$version" ] && [ -n "$kind" ] && [ -n "$arch" ] || die "$env_file is incomplete"
[ -n "$base" ] || base="$version"

image_json() {  # image_json <name> <ABP_*_IMAGE variable>
  ref=$(get "$2")
  [ -n "$ref" ] || die "$2 is not in $env_file"
  found=$(docker image inspect --format '{{.Id}}|{{json .RootFS.Layers}}' "$ref" 2>/dev/null) \
    || die "the installed image $ref is not in Docker"
  printf '"%s":{"ref":"%s","config_digest":"%s","diff_ids":%s}' \
    "$1" "$(printf '%s' "$ref" | json_escape)" "${found%%|*}" "${found#*|}"
}

printf '{"schema":"abp-base-info/1","version":"%s","kind":"%s","arch":"%s","base_version":"%s","sources":{},' \
  "$version" "$kind" "$arch" "$base"
printf '"env":{'
grep -v '^#' "$env_file" | grep '=' \
  | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/^\([^=]*\)=\(.*\)$/"\1":"\2"/' | sed '$!s/$/,/' | tr -d '\n'
printf '},"images":{'
image_json platform ABP_PLATFORM_IMAGE; printf ','
image_json edge ABP_EDGE_IMAGE; printf ','
image_json browser-sandbox ABP_BROWSER_SANDBOX_IMAGE
printf '}}\n'
