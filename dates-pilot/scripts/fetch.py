"""GET with a disk cache under VLRS_CACHE (default dates-pilot/.cache/), at most 1 request every 2 seconds."""
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
CACHE = os.environ.get('VLRS_CACHE') or os.path.join(HERE, '.cache')
UA = os.environ.get('VLRS_USER_AGENT') or 'lean-italian-law-dates-pilot'
_last = [0.0]


class Blocked(Exception):
    """The publisher refused or failed: the answer is not cached and the run stops."""


def key(url):
    return hashlib.sha256(url.encode()).hexdigest()[:32]


def get(url, offline=None):
    """Return (status, body bytes, meta). Every response is cached, errors too."""
    if offline is None:
        offline = os.environ.get('VLRS_OFFLINE') == '1'
    os.makedirs(CACHE, exist_ok=True)
    k = key(url)
    body_p = os.path.join(CACHE, k + '.body')
    meta_p = os.path.join(CACHE, k + '.json')
    if os.path.exists(meta_p):
        with open(meta_p) as f:
            meta = json.load(f)
        with open(body_p, 'rb') as f:
            return meta['status'], f.read(), meta
    if offline:
        raise RuntimeError('offline and not cached: ' + url)
    wait = float(os.environ.get('VLRS_GAP', '2')) - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, body, final, headers = r.status, r.read(), r.geturl(), dict(r.headers)
    except urllib.error.HTTPError as e:
        status, body, final, headers = e.code, e.read(), url, dict(e.headers)
    _last[0] = time.time()
    if status in (409, 429) or status >= 500 or b'bloccata dai sistemi di protezione' in body[:2000]:
        raise Blocked(f'{status} from {url}: not cached; stop and read the answer before asking again')
    meta = {
        'url': url,
        'final_url': final,
        'status': status,
        'retrieved': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'fingerprint': 'sha256:' + hashlib.sha256(body).hexdigest(),
        'bytes': len(body),
        'content_type': headers.get('Content-Type'),
    }
    with open(body_p, 'wb') as f:
        f.write(body)
    with open(meta_p, 'w') as f:
        json.dump(meta, f, indent=1)
    return status, body, meta


if __name__ == '__main__':
    for u in sys.argv[1:]:
        s, b, m = get(u)
        print(s, m['bytes'], m['fingerprint'], m['final_url'])
