# Contributing

1. Create a topic branch and describe the supported platform and Python version.
2. Keep changes focused and preserve the interactive and CLI entry points.
3. Run `python proxy_scraper.py --help` and `python -m py_compile proxy_scraper.py quick_check_live.py`.
4. Do not require live proxy sources or checker services for a basic validation.
5. Inspect the diff for generated result files, caches, credentials, and private traffic
   before committing.

Never commit proxy result lists, local caches, credentials, API keys, cookies, or captured
traffic. Security issues should be reported privately according to `SECURITY.md`.
