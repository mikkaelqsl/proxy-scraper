import requests, socks, time, concurrent.futures

LIVE_HTTP = '/data/data/com.termux/files/home/result/http_alive_20261227_030015.txt'
LIVE_SOCKS = '/data/data/com.termux/files/home/result/socks5_alive_20261227_030015.txt'
OUT = '/sdcard/Download/Telegram/live_proxies.txt'

def load(path, proto):
    out = []
    for l in open(path):
        l = l.strip()
        if not l:
            continue
        try:
            ip, port = l.rsplit(':', 1)
            out.append((ip, int(port), proto))
        except Exception:
            pass
    return out

def check(ip, port, proto, timeout=8):
    t0 = time.monotonic()
    if proto == 'HTTP':
        try:
            r = requests.get('http://httpbin.org/ip',
                             proxies={'http': f'http://{ip}:{port}',
                                      'https': f'http://{ip}:{port}'},
                             timeout=timeout)
            ok = r.status_code == 200
            ms = round((time.monotonic() - t0) * 1000, 1)
            return proto, ok, ms
        except Exception:
            return proto, False, -1.0
    else:
        try:
            s = socks.socksocket()
            s.set_proxy(socks.SOCKS5, ip, port)
            s.settimeout(timeout)
            s.connect(('httpbin.org', 80))
            ms = round((time.monotonic() - t0) * 1000, 1)
            s.close()
            return proto, True, ms
        except Exception:
            return proto, False, -1.0

proxies = load(LIVE_HTTP, 'HTTP') + load(LIVE_SOCKS, 'SOCKS5')
print(f'Testing {len(proxies)} previously-live proxies...', flush=True)

results = []
with concurrent.futures.ThreadPoolExecutor(max_workers=30) as ex:
    futs = {ex.submit(check, ip, port, proto): (ip, port, proto) for ip, port, proto in proxies}
    for f in concurrent.futures.as_completed(futs):
        ip, port, proto = futs[f]
        p, ok, ms = f.result()
        results.append((ip, port, p, ok, ms))

alive = sorted([(ip, port, proto, ms) for ip, port, proto, ok, ms in results if ok],
               key=lambda x: (x[3] if x[3] > 0 else 99999))
dead = [r for r in results if not r[3]]

with open(OUT, 'w') as f:
    f.write(f'# checked at {time.strftime("%Y-%m-%d %H:%M:%S")}\n')
    for ip, port, proto, ms in alive:
        f.write(f'{ip}:{port}  # {proto}  {ms}ms\n')

print(f'Live: {len(alive)}   Dead: {len(dead)}')
print(f'Saved -> {OUT}')
for ip, port, proto, ms in alive[:30]:
    print(f'  {ip}:{port}  {proto}  {ms}ms')
if len(alive) > 30:
    print(f'  ... ({len(alive)-30} more)')
