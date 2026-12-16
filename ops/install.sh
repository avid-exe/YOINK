#!/bin/bash
set -euo pipefail
base=/data/yoink
sha=${1:?revision required}
[[ $sha =~ ^[a-f0-9]{40}$ ]]
[[ $(cat /etc/instabox/identity) == m_agrh35ote375ygijyz3bewbxhq && $(hostname) == instabox-yoink ]]
release=$base/releases/$sha
test -f "$release/web/index.html"
exec 9>/run/lock/yoink-deploy
flock -n 9
getent group yoink >/dev/null || groupadd --system yoink
for role in worker api source engine import; do
  id "yoink-$role" >/dev/null 2>&1 || useradd --system -g yoink -M -s /usr/sbin/nologin "yoink-$role"
done
install -d -m 0750 -o root -g yoink "$base" "$base/library" "$base/releases"
chown yoink-import:yoink "$base/library"
install -d -m 0770 -o yoink-worker -g yoink "$base/state"
install -d -m 0750 -o yoink-worker -g yoink "$base/outputs"
install -d -m 0750 -o yoink-source -g yoink "$base/sources"
bash "$release/ops/engine-deps.sh"
install -d -m 0750 -o yoink-engine -g yoink "$base/incoming"
install -d -m 0700 /etc/yoink
if [[ ! -f /etc/yoink/api.env ]]; then
  (umask 077; echo YOINK_BIND=0.0.0.0; echo YOINK_GATEWAY_KEY="$(openssl rand -hex 32)") >/etc/yoink/api.env
  chmod 600 /etc/yoink/api.env
fi
if [[ ! -s $base/library/catalog.json ]]; then
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$release/service" python3 "$release/ops/library.py"
  chgrp yoink "$base/library/"*
fi
touch "$base/library/catalog.lock"
chown yoink-import:yoink "$base/library/catalog.lock"
runuser -u yoink-import -- env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$release/service" python3 "$release/service/posters.py"
install -m 0644 "$release/ops/yoink@.service" /etc/systemd/system/
install -d /etc/systemd/system/yoink@worker.service.d
printf '[Service]\nPrivateNetwork=true\nReadWritePaths=/data/yoink/outputs\n' >/etc/systemd/system/yoink@worker.service.d/isolation.conf
install -d /etc/systemd/system/yoink@source.service.d
printf '[Service]\nRuntimeDirectory=yoink-source\nRuntimeDirectoryMode=0750\nReadWritePaths=\nReadWritePaths=/data/yoink/sources\nRestrictAddressFamilies=AF_INET AF_UNIX AF_NETLINK\n' >/etc/systemd/system/yoink@source.service.d/source.conf
install -d /etc/systemd/system/yoink@engine.service.d
printf '[Service]\nPrivateNetwork=true\nRuntimeDirectory=yoink-engine\nRuntimeDirectoryMode=0750\nReadWritePaths=\nReadWritePaths=/data/yoink/incoming\nInaccessiblePaths=/data/yoink/state /data/yoink/outputs /etc/yoink /data/yoink/backups\nEnvironment=TMPDIR=/data/yoink/incoming\n' >/etc/systemd/system/yoink@engine.service.d/engine.conf
old=$(readlink "$base/current" || true)
install -m 0644 "$release/ops/yoink-backup.service" "$release/ops/yoink-backup.timer" /etc/systemd/system/
install -d -m 0700 "$base/backups"
systemctl daemon-reload
systemctl enable --now yoink-backup.timer
systemctl stop yoink@api yoink@worker yoink@source yoink@engine
touch "$base/state/jobs.sqlite"
chown yoink-worker:yoink "$base/state/jobs.sqlite"
find "$base/state" -maxdepth 1 -name 'jobs.sqlite*' -exec chmod 0660 {} +
ln -sfn "$release" "$base/current.next"
mv -Tf "$base/current.next" "$base/current"
systemctl enable --now yoink@worker yoink@api yoink@source yoink@engine
for attempt in {1..15}; do
  if curl -fsS http://127.0.0.1:5100/api/health | jq -e '.status=="ok"' >/dev/null; then exit 0; fi
  sleep 1
done
if [[ -n $old && $old != "$release" ]]; then
  ln -sfn "$old" "$base/current.next"
  mv -Tf "$base/current.next" "$base/current"
  systemctl restart yoink@worker yoink@api yoink@source yoink@engine
fi
exit 1

