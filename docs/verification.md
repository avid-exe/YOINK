# Private release verification

## Observed results

| Check | Result |
| --- | --- |
| Generated fixture | 3 seconds at 320 × 180. MP4 and MP3 returned real media bytes. |
| Internet Archive | A CC0 1,304,980-byte input yielded a 1,338,861-byte remux. A 1–4 second trim at 180p yielded 65,796 bytes. |
| Wikimedia Commons | Example.jpg was identified as 172 × 178. PNG output was 26,576 bytes. |
| Isolation and expiry | Independent cookie jars could not inspect or retrieve another job. Cancel, idempotency, interrupted-attempt recovery and expiry ran in the Linux integration suite. |
| Network policy | A mocked non-public DNS answer was rejected before connection. The native yt-dlp HTTP transport was exercised on a bounded fixture. |
| Browser | Edge at 390 pixels wide downloaded an MP4 from workstation and Vercel routes. No horizontal overflow. Theme switching worked. |
| Auth | Both the Vercel preview and the private published guest port returned 401 without credentials. |
| Backup restore | A ciphertext snapshot was copied to the workstation, decrypted there and restored into an isolated SQLite database. Integrity check passed with eight job records. |
| Resource observation | Following a trimmed video and image export, the worker service reported a peak of 60,039,168 bytes. This is a process-group observation across both jobs. |

## Findings addressed

The first install surfaced CRLF shell scripts and SQLite sidecars with insufficient group permissions for the separate API identity. Release archives now use LF, initialize shared database access during a stopped-service window and run integration tests before activation.

The source fetcher rejects unsupported schemes, cross-provider redirects, private addresses, over-budget bodies and unsupported licenses. Worker conversion uses a private network namespace. Imported media is parsed under a service account with process and memory limits. Source files are excluded from metadata backups. Source licenses are assertions in provider metadata.

Pyflakes, mypy and the high-severity Bandit scan ran on the Debian backend. Debian security data flagged installed OpenSSL, libpng and zlib packages for available fixes. The dedicated VM received the updates for those runtime packages and their matching development/provider packages. The follow-up package query returned no outstanding fixed advisories for those three runtime library groups. Other packages in the provider base image have available updates.

## Remaining coverage

No production cold boot, provider pause/cooldown drill or independent penetration test was performed. Provider interruption is covered by worker recovery tests and a persistent queue. Full cross-browser coverage, unattended off-machine backup rotation and a large-media delivery path remain open. Live automatic extraction is verified for the two providers above. Third-party extractor behavior for operator imports varies.

