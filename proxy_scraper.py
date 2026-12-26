#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Proxy Scraper & Checker v2.1
All-in-one: Scrape, Filter, Check, Save immediately
"""
import io, sys
# Force UTF-8 output on Windows so Rich renders cleanly
if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import os
import re
import time
import argparse
import threading
import ipaddress
from datetime import datetime
from dataclasses import dataclass
from typing import List, Dict, Set, Tuple, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import socks
import webbrowser
from bs4 import BeautifulSoup
from colorama import init as colorama_init
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import (
    Progress, SpinnerColumn, BarColumn, TextColumn,
    TimeElapsedColumn, MofNCompleteColumn, TaskProgressColumn
)
from rich.text import Text
from rich.align import Align
from rich import box
from rich.rule import Rule

# ─── Init ────────────────────────────────────────────────────────────────────
colorama_init(autoreset=True)
_stdout_utf8 = open(sys.stdout.fileno(), mode='w', encoding='utf-8', errors='replace', closefd=False)
console = Console(file=_stdout_utf8, highlight=False)

# ─── Constants ───────────────────────────────────────────────────────────────
VERSION     = "2.1"
RESULT_DIR  = os.path.join(os.path.dirname(os.path.abspath(__file__)), "result")
CHECK_URL   = "http://ip-api.com/json"   # returns JSON with 'country' field
TIMEOUT     = 10
PROXY_REGEX = re.compile(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}):(\d{2,5})\b")
PROTOCOLS   = ["HTTP", "HTTPS", "SOCKS4", "SOCKS5"]
ALL_PROTO   = "ALL"

BANNER = """[bold #ff69b4]
 █████  ████  ██  ██ ██  ██ █████   ████    █████ ██     █████  ██  ██ █████
██     ██  ██ █████  ██  ██ ██  ██ ██  ██  ██     ██    ██   ██ ██  ██ ██   ██
 ▀███  ██████ ██  ██ ██  ██ █████  ██████  ██     ██    ██   ██ ██  ██ ██   ██
    ██ ██  ██ ██  ██ ██  ██ ██ ▀██ ██  ██  ██     ██    ██   ██ ██  ██ ██   ██
█████  ██  ██ ██  ██  ████  ██  ██ ██  ██   █████ █████  █████   ████  █████

                   🌸 P R O X Y   S C R A P E R 🌸
               ┌─┐┬─┐┌─┐─┐ ┬┬ ┬  ┌─┐┌─┐┬─┐┌─┐┌─┐┌─┐┌─┐┬─┐
               ├─┘├┬┘│ │┌┴┬┘└┬┘  └─┘│  ├┬┘├─┤├─┘├─┘├─┤├┬┘
               ┴  ┴└─└─┘┴ └─ ┴   └─┘└─┘┴└─┴ ┴┴  ┴  ┴ ┴┴└─
[/bold #ff69b4]
[bold magenta]                      🌸 COPYRIGHT: MADE BY THE @SAKURA 🌸[/bold magenta]"""


# ─── Data classes ────────────────────────────────────────────────────────────

@dataclass
class ProxySource:
    name:     str
    url:      str
    src_type: str   # "api" | "github" | "html"
    protocol: str   # HTTP | HTTPS | SOCKS4 | SOCKS5


@dataclass
class Proxy:
    ip:       str
    port:     int
    protocol: str
    alive:    bool  = False
    latency:  float = -1.0
    country:  str   = "?"

    def __str__(self):
        return f"{self.ip}:{self.port}"

    def __hash__(self):
        return hash((self.ip, self.port, self.protocol))

    def __eq__(self, other):
        return (self.ip, self.port, self.protocol) == (other.ip, other.port, other.protocol)


# ─── Live file writer ─────────────────────────────────────────────────────────

class LiveWriter:
    """
    Opens one .txt file per protocol immediately and writes ip:port lines
    in real time as proxies are discovered / verified alive.
    File path: result/<protocol>_<tag>_<timestamp>.txt
    """
    def __init__(self, tag: str, timestamp: str, protocols: List[str]):
        os.makedirs(RESULT_DIR, exist_ok=True)
        self._lock: Dict[str, threading.Lock] = {}
        self._handles: Dict[str, io.TextIOWrapper] = {}
        self._counts: Dict[str, int] = {}
        self._paths: Dict[str, str] = {}
        self.tag = tag
        self.timestamp = timestamp
        for proto in protocols:
            path = os.path.join(
                RESULT_DIR,
                f"{proto.lower()}_captured_{timestamp}.txt"
                if tag == "captured"
                else f"{proto.lower()}_alive_{timestamp}.txt"
            )
            self._paths[proto] = path
            self._handles[proto] = open(path, "w", encoding="utf-8", buffering=1)  # line-buffered
            self._lock[proto]   = threading.Lock()
            self._counts[proto] = 0

    def write(self, proxy: Proxy):
        proto = proxy.protocol
        if proto not in self._handles:
            # Dynamic: open file for new protocol we didn't expect
            path = os.path.join(
                RESULT_DIR,
                f"{proto.lower()}_captured_{self.timestamp}.txt"
                if self.tag == "captured"
                else f"{proto.lower()}_alive_{self.timestamp}.txt"
            )
            self._paths[proto] = path
            self._handles[proto] = open(path, "w", encoding="utf-8", buffering=1)
            self._lock[proto]   = threading.Lock()
            self._counts[proto] = 0

        with self._lock[proto]:
            self._handles[proto].write(f"{proxy.ip}:{proxy.port}\n")
            self._counts[proto] += 1

    def close(self):
        for fh in self._handles.values():
            try:
                fh.flush()
                fh.close()
            except Exception:
                pass

    def paths(self) -> Dict[str, str]:
        return dict(self._paths)

    def counts(self) -> Dict[str, int]:
        return dict(self._counts)

    def total(self) -> int:
        return sum(self._counts.values())


# ─── Sources ─────────────────────────────────────────────────────────────────

def build_sources() -> List[ProxySource]:
    S = ProxySource
    return [
        # ── API / Raw Text Sources ────────────────────────────────
        S("ProxyScrape HTTP",          "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=10000&country=all",   "api", "HTTP"),
        S("ProxyScrape SOCKS4",        "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks4&timeout=10000&country=all", "api", "SOCKS4"),
        S("ProxyScrape SOCKS5",        "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks5&timeout=10000&country=all", "api", "SOCKS5"),
        S("Proxy-List.download HTTP",  "https://www.proxy-list.download/api/v1/get?type=http",    "api", "HTTP"),
        S("Proxy-List.download HTTPS", "https://www.proxy-list.download/api/v1/get?type=https",   "api", "HTTPS"),
        S("Proxy-List.download SOCKS4","https://www.proxy-list.download/api/v1/get?type=socks4",  "api", "SOCKS4"),
        S("Proxy-List.download SOCKS5","https://www.proxy-list.download/api/v1/get?type=socks5",  "api", "SOCKS5"),
        S("Spys.me HTTP",              "https://spys.me/proxy.txt",  "api", "HTTP"),
        S("Spys.me SOCKS",             "https://spys.me/socks.txt",  "api", "SOCKS5"),
        S("GeoNode HTTP",              "https://proxylist.geonode.com/api/proxy-list?limit=500&page=1&sort_by=lastChecked&sort_type=desc&protocols=http",   "api", "HTTP"),
        S("GeoNode SOCKS5",            "https://proxylist.geonode.com/api/proxy-list?limit=500&page=1&sort_by=lastChecked&sort_type=desc&protocols=socks5", "api", "SOCKS5"),

        # ── GitHub Raw Sources ────────────────────────────────────
        S("TheSpeedX HTTP",    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",    "github", "HTTP"),
        S("TheSpeedX SOCKS4",  "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt",  "github", "SOCKS4"),
        S("TheSpeedX SOCKS5",  "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt",  "github", "SOCKS5"),
        S("monosans HTTP",     "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",    "github", "HTTP"),
        S("monosans SOCKS4",   "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4.txt",  "github", "SOCKS4"),
        S("monosans SOCKS5",   "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt",  "github", "SOCKS5"),
        S("ShiftyTR HTTP",     "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt",    "github", "HTTP"),
        S("ShiftyTR HTTPS",    "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/https.txt",   "github", "HTTPS"),
        S("ShiftyTR SOCKS4",   "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/socks4.txt",  "github", "SOCKS4"),
        S("ShiftyTR SOCKS5",   "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/socks5.txt",  "github", "SOCKS5"),
        S("jetkai HTTP",       "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-http.txt",    "github", "HTTP"),
        S("jetkai HTTPS",      "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-https.txt",   "github", "HTTPS"),
        S("jetkai SOCKS4",     "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-socks4.txt",  "github", "SOCKS4"),
        S("jetkai SOCKS5",     "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-socks5.txt",  "github", "SOCKS5"),
        S("clarketm",          "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",               "github", "HTTP"),
        S("hookzof SOCKS5",    "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",                        "github", "SOCKS5"),
        S("roosterkid HTTP",   "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",                 "github", "HTTP"),
        S("sunny9577 HTTP",    "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/http_proxies.txt",   "github", "HTTP"),
        S("sunny9577 SOCKS5",  "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/socks5_proxies.txt", "github", "SOCKS5"),
        S("mertguvencli HTTP", "https://raw.githubusercontent.com/mertguvencli/http-proxy-list/main/proxy-list/data.txt",       "github", "HTTP"),
        S("ErcinDedeworken",   "https://raw.githubusercontent.com/ErcinDedeworken/proxy-list/main/proxy-list.txt",              "github", "HTTP"),
        S("UserR3X HTTP",      "https://raw.githubusercontent.com/UserR3X/proxy-list/main/online/http.txt",    "github", "HTTP"),
        S("UserR3X SOCKS4",    "https://raw.githubusercontent.com/UserR3X/proxy-list/main/online/socks4.txt",  "github", "SOCKS4"),
        S("UserR3X SOCKS5",    "https://raw.githubusercontent.com/UserR3X/proxy-list/main/online/socks5.txt",  "github", "SOCKS5"),
        S("saschazesiger HTTP","https://raw.githubusercontent.com/saschazesiger/Free-Proxies/master/proxies/http.txt",    "github", "HTTP"),
        S("saschazesiger SOCKS5","https://raw.githubusercontent.com/saschazesiger/Free-Proxies/master/proxies/socks5.txt","github", "SOCKS5"),
        S("HyperBeats HTTP",   "https://raw.githubusercontent.com/HyperBeats/proxy-list/main/http.txt",    "github", "HTTP"),
        S("HyperBeats SOCKS5", "https://raw.githubusercontent.com/HyperBeats/proxy-list/main/socks5.txt",  "github", "SOCKS5"),
        S("mmpx12 HTTP",       "https://raw.githubusercontent.com/mmpx12/proxy-list/master/http.txt",    "github", "HTTP"),
        S("mmpx12 HTTPS",      "https://raw.githubusercontent.com/mmpx12/proxy-list/master/https.txt",   "github", "HTTPS"),
        S("mmpx12 SOCKS4",     "https://raw.githubusercontent.com/mmpx12/proxy-list/master/socks4.txt",  "github", "SOCKS4"),
        S("mmpx12 SOCKS5",     "https://raw.githubusercontent.com/mmpx12/proxy-list/master/socks5.txt",  "github", "SOCKS5"),
        S("prxchk HTTP",       "https://raw.githubusercontent.com/prxchk/proxy-list/main/http.txt",    "github", "HTTP"),
        S("prxchk SOCKS4",     "https://raw.githubusercontent.com/prxchk/proxy-list/main/socks4.txt",  "github", "SOCKS4"),
        S("prxchk SOCKS5",     "https://raw.githubusercontent.com/prxchk/proxy-list/main/socks5.txt",  "github", "SOCKS5"),
        S("Zaeem20 HTTP",      "https://raw.githubusercontent.com/Zaeem20/FREE_PROXY_LIST/master/http.txt",    "github", "HTTP"),
        S("Zaeem20 SOCKS4",    "https://raw.githubusercontent.com/Zaeem20/FREE_PROXY_LIST/master/socks4.txt",  "github", "SOCKS4"),
        S("Zaeem20 SOCKS5",    "https://raw.githubusercontent.com/Zaeem20/FREE_PROXY_LIST/master/socks5.txt",  "github", "SOCKS5"),
        S("UptimerBot HTTP",   "https://raw.githubusercontent.com/UptimerBot/proxy-list/master/proxies/http.txt",    "github", "HTTP"),
        S("UptimerBot SOCKS4", "https://raw.githubusercontent.com/UptimerBot/proxy-list/master/proxies/socks4.txt",  "github", "SOCKS4"),
        S("UptimerBot SOCKS5", "https://raw.githubusercontent.com/UptimerBot/proxy-list/master/proxies/socks5.txt",  "github", "SOCKS5"),
        S("MuRongPIG HTTP",    "https://raw.githubusercontent.com/MuRongPIG/Proxy-Master/main/http.txt",    "github", "HTTP"),
        S("MuRongPIG SOCKS4",  "https://raw.githubusercontent.com/MuRongPIG/Proxy-Master/main/socks4.txt",  "github", "SOCKS4"),
        S("MuRongPIG SOCKS5",  "https://raw.githubusercontent.com/MuRongPIG/Proxy-Master/main/socks5.txt",  "github", "SOCKS5"),
        S("officialputuid HTTP","https://raw.githubusercontent.com/officialputuid/KangProxy/KangProxy/http/http.txt",      "github", "HTTP"),
        S("officialputuid SOCKS5","https://raw.githubusercontent.com/officialputuid/KangProxy/KangProxy/socks5/socks5.txt","github", "SOCKS5"),
        S("rdavydov HTTP",     "https://raw.githubusercontent.com/rdavydov/proxy-list/main/proxies/http.txt",   "github", "HTTP"),
        S("rdavydov SOCKS5",   "https://raw.githubusercontent.com/rdavydov/proxy-list/main/proxies/socks5.txt", "github", "SOCKS5"),

        # ── Web Scraping Sources ──────────────────────────────────
        S("Free-Proxy-List.net","https://free-proxy-list.net/",   "html", "HTTP"),
        S("SSLProxies.org",     "https://www.sslproxies.org/",    "html", "HTTPS"),
        S("US-Proxy.org",       "https://www.us-proxy.org/",      "html", "HTTP"),
        S("SOCKS-Proxy.net",    "https://www.socks-proxy.net/",   "html", "SOCKS4"),
    ]


# ─── Scraping helpers ─────────────────────────────────────────────────────────

def _extract_proxies(text: str, protocol: str) -> List[Proxy]:
    proxies = []
    for m in PROXY_REGEX.finditer(text):
        ip, port = m.group(1), int(m.group(2))
        try:
            ipaddress.ip_address(ip)
            if 1 <= port <= 65535:
                proxies.append(Proxy(ip=ip, port=port, protocol=protocol))
        except ValueError:
            pass
    return proxies


def _fetch_api(src: ProxySource, session: requests.Session) -> List[Proxy]:
    try:
        r = session.get(src.url, timeout=15)
        r.raise_for_status()
        if "geonode" in src.url:
            data = r.json().get("data", [])
            proxies = []
            for item in data:
                try:
                    protos = item.get("protocols", [src.protocol.lower()])
                    proto  = protos[0].upper() if protos else src.protocol
                    proxies.append(Proxy(ip=item["ip"], port=int(item["port"]), protocol=proto))
                except Exception:
                    pass
            return proxies
        return _extract_proxies(r.text, src.protocol)
    except Exception:
        return []


def _fetch_github(src: ProxySource, session: requests.Session) -> List[Proxy]:
    try:
        r = session.get(src.url, timeout=15)
        r.raise_for_status()
        return _extract_proxies(r.text, src.protocol)
    except Exception:
        return []


def _fetch_html(src: ProxySource, session: requests.Session) -> List[Proxy]:
    try:
        r = session.get(src.url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        proxies = []
        for table in soup.find_all("table"):
            for row in table.find_all("tr")[1:]:
                cols = row.find_all("td")
                if len(cols) >= 2:
                    try:
                        ip   = cols[0].get_text(strip=True)
                        port = int(cols[1].get_text(strip=True))
                        ipaddress.ip_address(ip)
                        if 1 <= port <= 65535:
                            proxies.append(Proxy(ip=ip, port=port, protocol=src.protocol))
                    except Exception:
                        pass
        return proxies
    except Exception:
        return []


_FETCH = {"api": _fetch_api, "github": _fetch_github, "html": _fetch_html}


def fetch_source(src: ProxySource, session: requests.Session) -> Tuple[ProxySource, List[Proxy]]:
    return src, _FETCH.get(src.src_type, _fetch_api)(src, session)


# ─── Proxy checker ────────────────────────────────────────────────────────────

def check_proxy(proxy: Proxy, timeout: int = TIMEOUT) -> Proxy:
    proto = proxy.protocol.upper()
    if proto in ("HTTP", "HTTPS"):
        pd = {
            "http":  f"http://{proxy.ip}:{proxy.port}",
            "https": f"http://{proxy.ip}:{proxy.port}",
        }
        try:
            t0 = time.monotonic()
            r  = requests.get(CHECK_URL, proxies=pd, timeout=timeout)
            ms = (time.monotonic() - t0) * 1000
            if r.status_code == 200:
                proxy.alive   = True
                proxy.latency = round(ms, 1)
                try:
                    proxy.country = r.json().get("country", "?")
                except Exception:
                    pass
        except Exception:
            proxy.alive = False
    elif proto in ("SOCKS4", "SOCKS5"):
        ver = socks.SOCKS4 if proto == "SOCKS4" else socks.SOCKS5
        try:
            s = socks.socksocket()
            s.set_proxy(ver, proxy.ip, proxy.port)
            s.settimeout(timeout)
            t0 = time.monotonic()
            s.connect(("ip-api.com", 80))
            ms = (time.monotonic() - t0) * 1000
            s.close()
            proxy.alive   = True
            proxy.latency = round(ms, 1)
        except Exception:
            proxy.alive = False
    return proxy


# ─── UI helpers ───────────────────────────────────────────────────────────────

_discord_opened = False

def print_banner():
    global _discord_opened
    console.print(BANNER)
    console.print(
        Align.center(
            Text(f"  v{VERSION}  |  Multi-threaded Proxy Scraper & Checker  ",
                 style="bold white on #ff69b4")
        )
    )
    console.print()
    if not _discord_opened:
        try:
            webbrowser.open("https://discord.com/invite/fDYM4t9Pwq")
            _discord_opened = True
            console.print(
                Align.center(
                    Text("🌸 Redirecting to Discord Support (https://discord.com/invite/fDYM4t9Pwq) 🌸",
                         style="bold #ff69b4")
                )
            )
            console.print()
        except Exception:
            pass


def print_stats(proxies: List[Proxy], checked: bool):
    table = Table(
        title="[bold #ff69b4]Session Statistics[/bold #ff69b4]",
        box=box.DOUBLE_EDGE,
        border_style="#ff69b4",
        show_footer=True,
        header_style="bold magenta",
    )
    table.add_column("Protocol", style="bold #ff69b4", footer="[bold]TOTAL[/bold]")
    table.add_column("Scraped",  justify="right",     footer=str(len(proxies)))
    if checked:
        table.add_column("Alive",       justify="right", style="magenta",
                         footer=str(sum(1 for p in proxies if p.alive)))
        table.add_column("Dead",        justify="right", style="white",
                         footer=str(sum(1 for p in proxies if not p.alive)))
        table.add_column("Avg Latency", justify="right", style="#ff69b4")

    by_proto: Dict[str, List[Proxy]] = {}
    for p in proxies:
        by_proto.setdefault(p.protocol, []).append(p)

    for proto in sorted(by_proto):
        pl    = by_proto[proto]
        alive = [p for p in pl if p.alive]
        lats  = [p.latency for p in alive if p.latency > 0]
        avg   = f"{sum(lats)/len(lats):.0f}ms" if lats else "N/A"
        if checked:
            table.add_row(proto, str(len(pl)), str(len(alive)),
                          str(len(pl) - len(alive)), avg)
        else:
            table.add_row(proto, str(len(pl)))

    console.print(table)
    console.print()


def ask_choice(prompt: str, choices: List[str], default: int = 0) -> str:
    console.print(f"\n[bold #ff69b4]{prompt}[/bold #ff69b4]")
    for i, c in enumerate(choices):
        marker = ">>" if i == default else "  "
        style  = "bold #ff69b4" if i == default else "white"
        console.print(f"  [{style}][{i+1}] {marker} {c}[/{style}]")
    while True:
        raw = console.input(
            f"\n[bold magenta]  Enter number [1-{len(choices)}] (default {default+1}): [/bold magenta]"
        ).strip()
        if raw == "":
            return choices[default]
        try:
            idx = int(raw) - 1
            if 0 <= idx < len(choices):
                return choices[idx]
        except ValueError:
            pass
        console.print("[red]  Invalid choice, try again.[/red]")


def ask_int(prompt: str, default: int, mn: int = 1, mx: int = 1000) -> int:
    while True:
        raw = console.input(
            f"\n[bold #ff69b4]{prompt}[/bold #ff69b4] [dim]({default})[/dim]: "
        ).strip()
        if raw == "":
            return default
        try:
            v = int(raw)
            if mn <= v <= mx:
                return v
            console.print(f"[red]  Enter a number between {mn} and {mx}.[/red]")
        except ValueError:
            console.print("[red]  Please enter a valid integer.[/red]")


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    raw  = console.input(f"\n[bold #ff69b4]{prompt} {hint}: [/bold #ff69b4]").strip().lower()
    if raw == "":
        return default
    return raw in ("y", "yes")


# ─── Core engine ──────────────────────────────────────────────────────────────

def run_scraper(
    protocols:     List[str],
    threads:       int,
    do_check:      bool,
    check_threads: int,
    timeout:       int,
) -> List[Proxy]:

    sources  = build_sources()
    if ALL_PROTO not in protocols:
        sources = [s for s in sources if s.protocol in protocols]

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    console.print(
        Panel(
            f"[bold]Sources:[/bold] [#ff69b4]{len(sources)}[/#ff69b4]   "
            f"[bold]Protocols:[/bold] [magenta]{', '.join(protocols)}[/magenta]   "
            f"[bold]Threads:[/bold] [#ff69b4]{threads}[/#ff69b4]   "
            f"[bold]Check:[/bold] [magenta]{'Yes' if do_check else 'No'}[/magenta]",
            title="[bold white]Configuration[/bold white]",
            border_style="#ff69b4",
        )
    )
    console.print()

    # ── Open captured files immediately ──────────────────────────────────────
    captured_writer = LiveWriter("captured", ts, protocols)
    proto_example = protocols[0].lower() if len(protocols) == 1 else "[protocol]"
    console.print(
        f"[dim]  Saving captured -> [#ff69b4]result/{proto_example}_captured_{ts}.txt[/#ff69b4][/dim]\n"
    )

    # ── Phase 1: Scraping ─────────────────────────────────────────────────────
    all_proxies: Set[Proxy] = set()
    seen_lock  = threading.Lock()
    session    = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; ProxyScraper/2.1)"})

    with Progress(
        SpinnerColumn(spinner_name="dots", style="#ff69b4"),
        TextColumn("[bold #ff69b4]{task.description}"),
        BarColumn(bar_width=38, style="#ff69b4", complete_style="magenta"),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:
        task = progress.add_task("[#ff69b4]Scraping sources...", total=len(sources))

        def _scrape_and_write(src: ProxySource):
            src_obj, found = fetch_source(src, session)
            new_proxies = []
            with seen_lock:
                for p in found:
                    if p not in all_proxies:
                        all_proxies.add(p)
                        new_proxies.append(p)
            for p in new_proxies:
                captured_writer.write(p)   # << immediate write
            return src_obj, len(new_proxies)

        with ThreadPoolExecutor(max_workers=threads) as executor:
            futures = {executor.submit(_scrape_and_write, src): src for src in sources}
            for future in as_completed(futures):
                src_obj, count = future.result()
                progress.advance(task)
                if count:
                    progress.log(
                        f"[#ff69b4]+OK[/#ff69b4] [dim]{src_obj.name}[/dim]  ->  "
                        f"[bold magenta]+{count}[/bold magenta] [dim]new proxies[/dim]"
                    )
                else:
                    progress.log(f"[dim]SKIP {src_obj.name} -> 0 new[/dim]")

    captured_writer.close()

    proxy_list = list(all_proxies)
    console.print(
        f"\n[bold #ff69b4]  >> Scraping done![/bold #ff69b4]  "
        f"Unique proxies: [bold magenta]{len(proxy_list)}[/bold magenta]"
    )

    # Print captured file summary
    for proto, path in captured_writer.paths().items():
        cnt = captured_writer.counts().get(proto, 0)
        console.print(
            f"  [dim]Saved[/dim] [bold white]{os.path.basename(path)}[/bold white] "
            f"[dim]({cnt} proxies)[/dim]"
        )
    console.print()

    if not proxy_list:
        return proxy_list

    # ── Phase 2: Checking (optional) ─────────────────────────────────────────
    if do_check:
        console.print(Rule("[bold #ff69b4]  Proxy Checker[/bold #ff69b4]", style="#ff69b4"))

        # Open alive files immediately
        alive_writer  = LiveWriter("alive", ts, protocols)
        console.print(
            f"[dim]  Saving alive -> [#ff69b4]result/{proto_example}_alive_{ts}.txt[/#ff69b4][/dim]\n"
        )

        alive_count   = 0
        dead_count    = 0
        checked_count = 0
        count_lock    = threading.Lock()

        with Progress(
            SpinnerColumn(spinner_name="line", style="#ff69b4"),
            TextColumn("[bold #ff69b4]{task.description}"),
            BarColumn(bar_width=38, style="#ff69b4", complete_style="magenta"),
            MofNCompleteColumn(),
            TaskProgressColumn(),
            TimeElapsedColumn(),
            console=console,
            transient=False,
        ) as progress:
            task = progress.add_task("[#ff69b4]Checking proxies...", total=len(proxy_list))

            def _check_and_write(p: Proxy) -> Proxy:
                result = check_proxy(p, timeout)
                if result.alive:
                    alive_writer.write(result)   # << immediate write on alive
                return result

            with ThreadPoolExecutor(max_workers=check_threads) as executor:
                futures = {executor.submit(_check_and_write, p): p for p in proxy_list}
                for future in as_completed(futures):
                    p = future.result()
                    with count_lock:
                        checked_count += 1
                        if p.alive:
                            alive_count += 1
                        else:
                            dead_count += 1
                    progress.advance(task)
                    progress.update(
                        task,
                        description=(
                            f"[#ff69b4]Checking... [magenta]{alive_count}[/magenta] alive / "
                            f"[white]{dead_count}[/white] dead"
                        ),
                    )

        alive_writer.close()

        console.print(
            f"\n[bold #ff69b4]  >> Check done![/bold #ff69b4]  "
            f"Alive: [bold magenta]{alive_count}[/bold magenta]  "
            f"Dead: [bold white]{dead_count}[/bold white]\n"
        )

        for proto, path in alive_writer.paths().items():
            cnt = alive_writer.counts().get(proto, 0)
            console.print(
                f"  [dim]Saved[/dim] [bold white]{os.path.basename(path)}[/bold white] "
                f"[dim]({cnt} alive proxies)[/dim]"
            )
        console.print()

    return proxy_list


# ─── Interactive menu ─────────────────────────────────────────────────────────

def interactive_menu():
    print_banner()
    console.print(Rule("[bold #ff69b4]  Setup[/bold #ff69b4]", style="#ff69b4"))

    proto_map = {
        "ALL  (HTTP + HTTPS + SOCKS4 + SOCKS5)": ["HTTP", "HTTPS", "SOCKS4", "SOCKS5"],
        "HTTP":            ["HTTP"],
        "HTTPS":           ["HTTPS"],
        "SOCKS4":          ["SOCKS4"],
        "SOCKS5":          ["SOCKS5"],
        "HTTP + HTTPS":    ["HTTP", "HTTPS"],
        "SOCKS4 + SOCKS5": ["SOCKS4", "SOCKS5"],
        "HTTP + SOCKS5":   ["HTTP", "SOCKS5"],
    }
    proto_str  = ask_choice("Select proxy protocol(s) to scrape:", list(proto_map.keys()))
    protocols  = proto_map[proto_str]

    scrape_threads = ask_int(
        "Scraping threads (sources fetched in parallel):", default=20, mn=1, mx=100
    )

    do_check = ask_yes_no("Check / validate proxies after scraping?", default=True)

    check_threads = 100
    check_timeout = TIMEOUT
    if do_check:
        check_threads = ask_int(
            "Checker threads (higher = faster, more CPU/RAM):", default=100, mn=1, mx=1000
        )
        check_timeout = ask_int(
            "Check timeout in seconds:", default=10, mn=1, mx=60
        )

    console.print()
    console.print(Rule("[bold #ff69b4]  Starting[/bold #ff69b4]", style="#ff69b4"))
    console.print()

    t0 = time.monotonic()
    proxy_list = run_scraper(
        protocols=protocols,
        threads=scrape_threads,
        do_check=do_check,
        check_threads=check_threads,
        timeout=check_timeout,
    )
    elapsed = time.monotonic() - t0

    if proxy_list:
        console.print(Rule("[bold #ff69b4]  Summary[/bold #ff69b4]", style="#ff69b4"))
        print_stats(proxy_list, checked=do_check)

    console.print(f"[bold magenta]  All files saved in:[/bold magenta] [white]{RESULT_DIR}[/white]")
    console.print(f"[bold magenta]  Total time: {elapsed:.1f}s[/bold magenta]\n")


# ─── CLI argument mode ────────────────────────────────────────────────────────

def cli_mode():
    parser = argparse.ArgumentParser(
        description="Proxy Scraper & Checker v2.1",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python proxy_scraper.py                               # Interactive menu
  python proxy_scraper.py -p HTTP SOCKS5                # Scrape HTTP + SOCKS5
  python proxy_scraper.py -p ALL -c                     # Scrape all, then check
  python proxy_scraper.py -p SOCKS5 -c -t 50 -ct 300
        """,
    )
    parser.add_argument("--protocol", "-p", nargs="+", choices=PROTOCOLS + ["ALL"],
                        default=None, metavar="PROTO",
                        help="Protocol(s): HTTP HTTPS SOCKS4 SOCKS5 ALL")
    parser.add_argument("--threads",       "-t",  type=int, default=20,
                        help="Scraping threads (default 20)")
    parser.add_argument("--check",         "-c",  action="store_true",
                        help="Check proxies after scraping")
    parser.add_argument("--check-threads", "-ct", type=int, default=100,
                        help="Checker threads (default 100)")
    parser.add_argument("--timeout",       "-to", type=int, default=TIMEOUT,
                        help=f"Check timeout seconds (default {TIMEOUT})")
    parser.add_argument("--interactive",   "-i",  action="store_true",
                        help="Force interactive menu")

    args = parser.parse_args()

    if args.interactive or args.protocol is None:
        interactive_menu()
        return

    protocols = args.protocol
    if "ALL" in protocols:
        protocols = PROTOCOLS

    print_banner()
    t0 = time.monotonic()
    proxy_list = run_scraper(
        protocols=protocols,
        threads=args.threads,
        do_check=args.check,
        check_threads=args.check_threads,
        timeout=args.timeout,
    )
    elapsed = time.monotonic() - t0

    if proxy_list:
        print_stats(proxy_list, checked=args.check)

    console.print(f"[bold magenta]  All files in:[/bold magenta] [white]{RESULT_DIR}[/white]")
    console.print(f"[bold magenta]  Total time: {elapsed:.1f}s[/bold magenta]\n")


# ─── Entry point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        cli_mode()
    except KeyboardInterrupt:
        console.print("\n\n[bold red]  !! Interrupted by user. Exiting.[/bold red]\n")
        sys.exit(0)
