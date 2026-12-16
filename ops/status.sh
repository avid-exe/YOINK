#!/bin/bash
set -eu
systemctl show yoink@api yoink@source yoink@worker --property=Id,ActiveState,NRestarts,MemoryCurrent,MemoryPeak,CPUUsageNSec
df -h /data
df -i /data
du -sh /data/yoink/{outputs,sources,library,state,backups}
cat /proc/net/dev
python3 - <<'PY'
import sqlite3,time
db=sqlite3.connect('file:/data/yoink/state/jobs.sqlite?mode=ro',uri=True)
print('Job counts',db.execute('select state,count(*) from jobs group by state').fetchall())
print('Worker heartbeat age (seconds)',int(time.time())-db.execute('select seen from heartbeat').fetchone()[0])
PY

