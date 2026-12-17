# YOINK!

Paste an eligible link, inspect its media details, choose an output and download it. The public site uses the original Sticky Blob artwork, platform tiles, light and dark themes, responsive controls and animated background.

**Public site** — https://yoink-topaz.vercel.app  
**Local SSH preview** — http://127.0.0.1:5173 while the operator tunnel is connected.

## Downloads

Paste a public media link to see its preview and available formats. For video, YOINK shows the frame dimensions, codec, bitrate, frame rate and estimated file size when available. Choose maximum quality to keep compatible source streams, or select a smaller size, trim a clip or extract MP3 audio.

Eligible TikTok posts also offer **Download original HD** with the file size on the button. Availability depends on the post. Your browser handles that download directly. Standard exports show transfer progress and a Cancel button in YOINK.

## Source support

The directory lists 23 platforms. It includes every provider with a verified full export, plus widely used services with partial download or playback support. Provider adapters use yt-dlp, gallery-dl, public APIs and direct HTTP. FFmpeg prepares supported exports. See the [per-platform sample results](docs/platform-checks.md) for verified exports and provider blockers.

## Architecture

Production deployments on `main` are built by the existing Vercel Git integration. The `Record Vercel production deployment` workflow mirrors Vercel's commit status into GitHub Deployments for the `Production` environment (limited to `main`), reporting pending, in-progress, successful and failed states with the live URL. The Vercel function serves the frontend bundle, and calls the private HTTPS InstaBox port using two server-held credentials. Each browser gets an independent HttpOnly job-ownership cookie. The local tunnel connects to the same VM API. Python's HTTP and SQLite libraries keep the services small. The frontend uses the artifact's existing DOM and Canvas code. No frontend build or package installation is required.

The API records jobs transactionally in SQLite WAL mode. The systemd worker holds an exclusive lock for its lifetime, recovers interrupted attempts on startup, converts inside a private network namespace, validates the result, and publishes it with an atomic rename. The serialized source service fetches provider metadata, validates licenses, pins HTTPS connections to verified public IPv4 addresses and rechecks redirect destinations. It stages bounded source files on the persistent disk. Data from the browser never becomes a shell command.

Job artifacts expire after 30 minutes. Terminal metadata is retained for about a day. The source cache holds at most 32 files and prunes unused entries after one hour. Built-in and operator-approved library assets have independent retention. The single-file limit is 64 MiB. The browser retrieves larger standard exports in 3 MiB ranges and checks each part before saving the file.

## Environment configuration

| Where | What to configure |
| --- | --- |
| Local sample or SSH preview | No project `.env` or media-provider API key is required. The SSH preview uses your existing SSH access. |
| InstaBox VM | The installer creates `/etc/yoink/api.env` with `YOINK_BIND` and `YOINK_GATEWAY_KEY` on first install. The API reads it through systemd. |
| Vercel | Set `BACKEND_URL` to the private backend endpoint, `YOINK_PORT_TOKEN` to its access token, and `YOINK_GATEWAY_KEY` to the same key used by the VM API. Keep both credentials in server-side environment settings. |

Original HD requires no additional API key on any of these hosts.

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
node --check web/interface.js
node --check web/background.js
node --check web/app.js
node --check web/results.js
node --check api/gateway.mjs
node --check ops/record-vercel-deployment.mjs
```

See [release verification](docs/verification.md), [operations](docs/operations.md), [security](SECURITY.md) and [contributing](CONTRIBUTING.md). No license grant for the supplied brand artwork is assumed.

