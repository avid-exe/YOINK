# Private deployment

The dedicated machine is named yoink and the guest hostname is instabox-yoink. The deployment scripts pin its provider ID. Debian 13 presents 4 CPUs, 7.8 GiB RAM, 4 GiB swap and a 20 GiB ext4 /data volume. /tmp is approximately 985 MiB tmpfs. The provider reported a 120-minute maximum for the inspected run. Never use a timer or health check to wake the machine. Pause, cooldown and manual stops can interrupt processing.

## Services and files

| Location | Purpose |
| --- | --- |
| /data/yoink/releases/<sha> | Root-owned code |
| /data/yoink/current | Active release |
| /data/yoink/state | Queue and worker lock |
| /data/yoink/library | Reviewed source assets |
| /data/yoink/sources | Bounded expiring network imports |
| /data/yoink/outputs | Private finished files |
| /etc/yoink/api.env | Gateway key and bind address |
| /etc/yoink/backup-recipient.pem | Workstation's public encryption certificate |

systemd supervises yoink@api, yoink@source and yoink@worker under separate system accounts. The API listens on 5100. Only that port is published, with private port authentication. Worker limits are 640 MiB, 180% CPU, 48 tasks and 40 MiB per file. Large media belongs on /data. The release was exercised with Debian FFmpeg 7.1.6, yt-dlp 2025.04.30, Python 3.13.5 and Pillow 11.1.0.

## Release and recovery

Run the test suite on a disk-backed temporary directory with FFmpeg, yt-dlp and Pillow installed. On the connected workstation, ops/deploy.ps1 takes a temporary InstaBox SSH login, verifies the machine ID, uploads the checked-out commit and activates its versioned release. Supply only reviewed commits. The release script stops intake and shuts down the worker before switching the symlink. Interrupted work is retried up to three attempts. Health includes a recent worker heartbeat. The previous release stays available.

GitHub's manual Deploy approved main revision workflow requires the production environment secret YOINK_INSTABOX_API_KEY and variable YOINK_MACHINE_ID. Use a dedicated, expiring deployment grant. The workflow checks control-plane state before dispatch. The fixed VM entry point verifies the exact main revision and runs integration tests on the VM before activation. Refresh expired grants through the provider. Vercel uses its own project integration, with production secrets listed in .env.example. Preview-environment secrets are separate.

To roll back compatible code, identify the previous SHA from /data/yoink/releases, confirm the service can read the current database schema, and invoke sudo bash /data/yoink/releases/<sha>/ops/install.sh <sha>. The release installer preserves queue state. For incompatible schemas, preserve the live database and request a separate recovery decision.

## Backups and monitoring

The running guest creates an encrypted metadata snapshot daily with yoink-backup.timer. Its SQLite online backup includes a database integrity check. The encrypted package contains the queue, API configuration and library manifest. Raw media is excluded. Keep the private recipient key in the operator's protected workstation folder. Copy the latest .cms file to separate storage and use ops/verify_backup.py to decrypt it and open the restored database in an isolated directory. Rotate the certificate before expiration. Seven encrypted snapshots are retained on the VM. The daily timer does not synchronize backups off-machine.

Run sudo bash /data/yoink/current/ops/status.sh for service state, worker heartbeat, queue counts, resource peaks, interface counters and disk/inode usage. Use systemctl status yoink-backup.timer and journalctl -u yoink@api -u yoink@source -u yoink@worker for local diagnostics. An external monitoring or notification destination is not configured.

## Owner access

The hosted preview prompts for the username yoink and the generated password. Revoke access by rotating YOINK_PREVIEW_PASSWORD in Vercel and redeploying. Rotate the InstaBox private port token and update only the server-side Vercel setting. The workstation preview uses an SSH local forward bound to 127.0.0.1. Revoking the temporary login or suspending the machine can disconnect it.

## Release limitations

There is no anonymous intake. On-demand support is limited to reviewed providers and media classes. Hosted download size is limited by the gateway. The operator importer uses yt-dlp for explicitly reviewed links and depends on extractor compatibility. Do not pass user-submitted URLs to the operator importer. Routine host patching, off-site backup rotation, cold boot and provider-level lifecycle drills require operator scheduling.

