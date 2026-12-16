#!/bin/bash
# Executed over the operator's SSH connection, before activating a release.
set -euo pipefail
sha=$1
[[ $sha =~ ^[0-9a-f]{40}$ && $2 =~ ^[0-9a-f]{64}$ ]]
grep -Fxq m_agrh35ote375ygijyz3bewbxhq /etc/instabox/identity
test "$(hostname)" = instabox-yoink
archive=/data/tmp/yoink-$sha.tar
test "$(sha256sum "$archive" | cut -d' ' -f1)" = "$2"
testdir=$(mktemp -d /data/tmp/yoink-check.XXXXXXXX)
tar --no-same-owner -xf "$archive" -C "$testdir"
(cd "$testdir" && TMPDIR=/data/tmp python3 -B -m unittest discover -s tests -v)
sudo mkdir -p /data/yoink/releases
target=/data/yoink/releases/$sha
if ! sudo test -d "$target"; then
  staged=$(sudo mktemp -d /data/yoink/releases/.stage.XXXXXXXX)
  sudo tar --no-same-owner -xf "$archive" -C "$staged"
  sudo chmod 0755 "$staged"
  sudo mv -T "$staged" "$target"
fi
sudo bash "$target/ops/install.sh" "$sha"
test "$(sudo readlink /data/yoink/current)" = "$target"
case "$testdir" in /data/tmp/yoink-check.????????) find "$testdir" -depth -delete;; esac
unlink "$archive"

