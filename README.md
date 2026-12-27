# Proxy Scraper & Checker

Multi-threaded proxy scraper that pulls free proxies from ~45 public sources (HTTP, HTTPS, SOCKS4, SOCKS5), deduplicates them, optionally verifies which are alive, and writes results to `result/` in real time.

Use this tool only for systems and traffic you are authorized to inspect. A proxy list is
untrusted input: proxy availability does not imply anonymity, confidentiality, integrity,
or permission to route another party's traffic through it.

Original script by **@SAKURA**, packaged for Linux / macOS / Termux.

## Features

- Scrapes ~45 sources: ProxyScrape, Proxy-List.download, Spys.me, GeoNode, plus raw GitHub lists and HTML table sites (free-proxy-list.net, sslproxies.org, etc.)
- Deduplicates by `ip:port:protocol`
- Optional multi-threaded checker (HTTP via `requests`, SOCKS via PySocks) against `ip-api.com` / `httpbin.org`
- Live-writing output files: `result/<protocol>_captured_<timestamp>.txt` and `result/<protocol>_alive_<timestamp>.txt`
- Interactive menu or CLI flags
- Rich terminal UI (progress bars, stats table, banner)

## Requirements

- Python 3.9+
- Intended for Windows, Linux, macOS, or Termux (Android); validation for this repository
  was performed on Termux/Android, so test dependencies and browser behavior on other
  platforms before relying on them.
- On Termux: `pkg install python libxml2 libxslt` then `pip install -r requirements.txt`
  - If `lxml` fails to build, edit `proxy_scraper.py` and change `BeautifulSoup(r.text, "lxml")` to `BeautifulSoup(r.text, "html.parser")`

## Install

```bash
pip install -r requirements.txt
```

## Usage

Interactive menu (no args):

```bash
python proxy_scraper.py
```

CLI mode:

```bash
# Scrape HTTP + SOCKS5 and check them
python proxy_scraper.py -p HTTP SOCKS5 -c

# All protocols, 50 scrape threads, 300 checker threads, 10s timeout
python proxy_scraper.py -p ALL -c -t 50 -ct 300 -to 10
```

| Flag | Description | Default |
|------|-------------|---------|
| `-p, --protocol` | `HTTP HTTPS SOCKS4 SOCKS5 ALL` (one or more) | interactive |
| `-t, --threads` | Scraping threads | 20 |
| `-c, --check` | Check proxies after scraping | off |
| `-ct, --check-threads` | Checker threads | 100 |
| `-to, --timeout` | Check timeout (seconds) | 10 |
| `-i, --interactive` | Force interactive menu | — |

Interactive mode asks for protocols, scraper threads, whether to check, checker threads,
and timeout. CLI mode accepts the same controls through flags. Keep thread counts and
timeouts bounded on mobile devices; each checker worker creates network activity against
the configured check service.

On Windows you can double-click `run.bat` or run `python proxy_scraper.py`.

## Output

All results are saved under `result/` next to the script:

```
result/
├── http_captured_<timestamp>.txt    # every scraped proxy
├── http_alive_<timestamp>.txt       # proxies that passed the check
├── socks5_captured_<timestamp>.txt
└── socks5_alive_<timestamp>.txt
```

Each line is `ip:port`.

Captured files contain scraped candidates for the selected protocol. Alive files contain
only candidates that passed the configured check at that time. HTTP/HTTPS and SOCKS4/SOCKS5
checks use different client paths, so a result is protocol-specific and can become stale
immediately after it is written.

## Quick re-check helper

`quick_check_live.py` takes two alive-list files (`http_alive_*.txt` and `socks5_alive_*.txt`), re-tests them against `httpbin.org/ip`, and writes the still-live proxies sorted by latency. Edit the `LIVE_HTTP`, `LIVE_SOCKS`, and `OUT` paths at the top before running:

```bash
python quick_check_live.py
```

## Notes

- Free proxy lists go stale quickly; expect a large fraction of scraped proxies to fail the check.
- The script opens a Discord support link in a browser when the banner prints. This is an
  intentional side effect of `print_banner()`; review or remove that call in a local copy if
  browser opening is unsuitable for your environment.
- On mobile/Android, lower `-ct` (e.g. 40) to avoid excessive CPU/RAM use.
- A successful check means only that the proxy answered the narrow test request. It does not
  establish that the relay is safe, private, stable, or suitable for sensitive traffic.

## Maintenance and validation

Use `python proxy_scraper.py --help` to verify the CLI after dependency updates. Keep the
checker endpoints and source URLs under review because public lists and third-party APIs
change frequently. Do not store credentials, private traffic, or generated result files in
the repository.
