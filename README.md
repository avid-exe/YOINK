# YOINK!

Paste an eligible link, inspect its media details, choose an output and download it. The private preview uses the original Sticky Blob artwork, platform tiles, light and dark themes, responsive controls and animated background.

**Hosted preview** — https://yoink-topaz.vercel.app  
**Local SSH preview** — http://127.0.0.1:5173 while the operator tunnel is connected.

## Source support

| Source | Eligibility | Available outputs |
| --- | --- | --- |
| YOINK color study | Built-in three-second fixture generated on the VM | MP4, MP3 |
| Internet Archive | Public movie detail URL, CC0 or public-domain mark, public H.264 MP4 no larger than 3.5 MB, 720p and 15 minutes maximum | MP4, MP3 when audio exists |
| Wikimedia Commons | File page for a public-domain or CC0 JPEG or PNG with no declared restrictions, maximum 3.5 MB, 2.5 megapixels and 2048 pixels per side | JPG, PNG |
| Operator library | Reviewed, permitted public MP4 imported ahead of time | MP4 and MP3 according to stream inspection |
| Remaining platform directory | Hostname recognition. Catalog labels indicate eligibility | No automatic extraction |

The Archive clip “Animated Floating Spheres On Water” declares CC0 and allows downloading and remixing. The downloadable formats depend on the streams actually present. Wikimedia’s Example.jpg is a small public-domain image fixture.

## Architecture

The Vercel function authenticates private preview users, serves the frontend bundle, and calls the private HTTPS InstaBox port using two server-held credentials. Each browser gets an independent HttpOnly job-ownership cookie. The local tunnel connects to the same VM API. Python's HTTP and SQLite libraries keep the services small. The frontend uses the artifact's existing DOM and Canvas code. No frontend build or package installation is required.

The API records jobs transactionally in SQLite WAL mode. The systemd worker holds an exclusive lock for its lifetime, recovers interrupted attempts on startup, converts inside a private network namespace, validates the result, and publishes it with an atomic rename. The serialized source service fetches provider metadata, validates licenses, pins HTTPS connections to verified public IPv4 addresses and rechecks redirect destinations. It stages bounded source files on the persistent disk. Data from the browser never becomes a shell command.

Job artifacts expire after 30 minutes. Terminal metadata is retained for about a day. The source cache holds at most 32 files and prunes unused entries after one hour. Built-in and operator-approved library assets have independent retention. Hosted delivery is bounded to 4 MB per file. The SSH path also supports larger operator-library files.

## Running locally

Use Linux or WSL with Python 3.11+, FFmpeg, Pillow and yt-dlp. From the project root:

```sh
export YOINK_DATA="$(mktemp -d)"
mkdir -p "$YOINK_DATA/library"
PYTHONPATH=service python3 ops/library.py
python3 service/worker.py &
PORT=5173 python3 service/api.py
```

Open http://127.0.0.1:5173. This setup runs the sample and operator library. On-demand remote imports use the systemd source service described in the runbook. The workstation preview serves the frontend locally and forwards API requests over SSH. Start it with `node ops/preview.mjs <temporary-InstaBox-login>`.

## Testing and operations

```sh
TMPDIR=/path/to/disk-with-1GiB-free python3 -m unittest discover -s tests -v
node --check web/app.js
node --check api/gateway.mjs
```

See [release verification](docs/verification.md), [operations](docs/operations.md), [security](SECURITY.md) and [contributing](CONTRIBUTING.md). No license grant for the supplied brand artwork is assumed.

