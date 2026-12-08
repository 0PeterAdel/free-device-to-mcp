# Download website

GitHub Pages source: `main` branch, `/docs` folder. In repository Settings → Pages, choose Deploy from a branch, main, /docs. The site is static; no backend, credentials or analytics.

When changing `install-linux.sh`, copy its exact bytes to `docs/downloads/install-linux.sh`; `python -m unittest discover -s tests -p test_download_site.py -v` checks parity and local links. Windows preview links to the official workflow rather than an expiring artifact or unpublished release.
