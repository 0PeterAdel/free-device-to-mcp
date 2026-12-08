# Download website

GitHub Pages source: `main` branch, `/docs` folder. In repository Settings → Pages, choose Deploy from a branch, main, /docs. The site is static; no backend, credentials or analytics.

When changing `install-linux.sh`, copy its exact bytes to `docs/downloads/install-linux.sh`; `python -m unittest discover -s tests -p test_download_site.py -v` checks parity and local links. Windows direct downloads appear only after the public preview release contains all three EXE assets. The main-only packaging workflow verifies all artifact manifests before publishing the fixed preview tag; later builds never overwrite it.
