# Proxy Scraper & Checker

Multi-threaded proxy scraper that pulls free proxies from ~45 public sources (HTTP, HTTPS, SOCKS4, SOCKS5), deduplicates them, optionally verifies which are alive, and writes results to `result/` in real time.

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
- Windows, Linux, macOS, or Termux (Android)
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

## Quick re-check helper

`quick_check_live.py` takes two alive-list files (`http_alive_*.txt` and `socks5_alive_*.txt`), re-tests them against `httpbin.org/ip`, and writes the still-live proxies sorted by latency. Edit the `LIVE_HTTP`, `LIVE_SOCKS`, and `OUT` paths at the top before running:

```bash
python quick_check_live.py
```

## Notes

- Free proxy lists go stale quickly; expect a large fraction of scraped proxies to fail the check.
- The script opens a Discord support link in a browser when the banner prints. Remove the `webbrowser.open(...)` call in `print_banner()` if you don't want that.
- On mobile/Android, lower `-ct` (e.g. 40) to avoid excessive CPU/RAM use.
