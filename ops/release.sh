#!/bin/bash
# Fixed production entrypoint. The invoking user is the deployment account.
set -euo pipefail
sha=${1:?expected SHA}
[[ $sha =~ ^[0-9a-f]{40}$ ]]
[[ $(cat /etc/instabox/identity) == m_agrh35ote375ygijyz3bewbxhq ]]
origin=https://github.com/avid-exe/YOINK.git
head=$(git ls-remote "$origin" refs/heads/main | cut -f1)
[[ $head == "$sha" ]]
stage=$(mktemp -d /data/tmp/yoink-release.XXXXXXXX)
git clone -q --depth=1 --branch main "$origin" "$stage/src"
[[ $(git -C "$stage/src" rev-parse HEAD) == "$sha" ]]
(cd "$stage/src"; TMPDIR=/data/tmp python3 -B -m unittest discover -s tests -v)
git -C "$stage/src" archive -o "$stage/release.tar" HEAD
target=/data/yoink/releases/$sha
if ! sudo test -d "$target"; then
  prepared=$(sudo mktemp -d /data/yoink/releases/.stage.XXXXXXXX)
  sudo tar --no-same-owner -xf "$stage/release.tar" -C "$prepared"
  sudo chmod 755 "$prepared"
  sudo mv -T "$prepared" "$target"
fi
sudo bash "$target/ops/install.sh" "$sha"

