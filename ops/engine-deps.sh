#!/bin/bash
set -euo pipefail
base=/data/yoink/tools
install -d -m 0755 "$base"
wheel() {
  local package=$1 version=$2 digest=$3 name=$4
  local dest="$base/$name-$version.whl" tmp
  if [[ -f $dest ]] && echo "$digest  $dest" | sha256sum -c --status; then return; fi
  tmp=$(mktemp "$base/.package.XXXXXXXX")
  curl -fsSL --proto '=https' --max-time 45 "https://pypi.org/pypi/$package/$version/json" |
    jq -er --arg hash "$digest" '.urls[] | select(.digests.sha256==$hash) | .url' |
    xargs -I '{}' curl --proto '=https' -fsSL --max-time 60 '{}' -o "$tmp"
  echo "$digest  $tmp" | sha256sum -c --status
  chmod 0644 "$tmp"
  mv -T "$tmp" "$dest"
}
wheel yt-dlp 2026.12.12 76b13e5485f34841bf10807be1103bb9d8e0551c0aef9aedbfd0e8eb69d9d974 yt
wheel gallery-dl 1.32.22 f174599733cb80aa579efc14304850de9b1704f217b220b52bbd34f9d5187655 gallery

