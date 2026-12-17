# Contributing

Contributions are welcome through focused issues and pull requests. Keep changes small, explain the user-visible effect, and avoid unrelated formatting or dependency churn.

## Before you start

- Preserve the supplied mascot artwork, platform colors and reduced-motion behavior.
- Keep the frontend build-free: it is static HTML, CSS and JavaScript served by the gateway.
- Use small authorized media fixtures and never commit credentials, job files or provider tokens.
- Changes to source eligibility must be reflected in `docs/platform-checks.md` and covered by tests.

## Local checks

Run the syntax checks that match the Validate workflow:

```sh
node --check web/interface.js
node --check web/background.js
node --check web/app.js
node --check web/results.js
node --check api/gateway.mjs
git diff --check
```

Run the Python checks on Linux or WSL with FFmpeg, Pillow and yt-dlp installed:

```sh
pyflakes3 service ops tests
mypy --ignore-missing-imports service
bandit -q -r service -lll
python3 -m compileall -q service ops tests
TMPDIR=/path/to/disk-with-1GiB-free python3 -m unittest discover -s tests -v
```

The full test suite needs a temporary directory with at least 1 GiB free. See the README for the local preview setup using `ops/preview.mjs`.

## Pull requests

1. Open or reference an issue for the problem or improvement.
2. Create a branch from `main` and keep the commit history focused.
3. Include the test commands you ran and their outcome in the pull request description.
4. Note any change to source eligibility, security boundaries or storage behavior explicitly.

Maintainers merge after the required checks pass. Do not bypass required checks or branch protection.
