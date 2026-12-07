"""Smoke test for the v30 Function URL, run by lambda-v30.yml after each deploy.

Prints a Markdown summary: cold start, warm latency (p50/p95 over 20 requests),
and one request per status. Only test queries written here are sent, and no
listing text is printed. Exits 1 if a required check fails.
Usage: python3 smoke_v30.py <function-url> <site-origin>
"""
import json
import statistics
import sys
import time
import urllib.error
import urllib.request

URL = sys.argv[1].rstrip('/') + '/api/search'
ORIGIN = sys.argv[2]
FIELDS = ['id', 'name', 'text', 'neighbourhood', 'room_type', 'accommodates', 'bedrooms',
          'price', 'min_nights', 'rating', 'n_reviews', 'is_bookable_next_year']

# Arfiace's own smoke query (StayWise-ML-v30 smoke_test.py): expected status "matches".
MATCHES = {'query': 'We are travelling without the dog this time. The car, however, needs somewhere free to stay overnight.',
           'filters': {'areas': ['Pasadena'], 'max_price': 300}, 'limit': 3}
STATUS_TESTS = [
    ('matches', [MATCHES]),
    # A pool is not one of the three supported needs.
    ('needs_clarification', [{'query': 'I need a place with a pool.'}]),
    # The cheapest Pasadena quote in the v30 catalog is $14.
    ('no_hard_matches', [{'query': 'I need to bring my dog.', 'filters': {'areas': ['Pasadena'], 'max_price': 10}}]),
    # Small areas (3-4 listings) whose descriptions never mention pets: the dog gate
    # should accept none. Tried in order until one returns the status.
    ('no_confident_matches', [{'query': 'I need to bring my dog.', 'filters': {'areas': [a]}}
                              for a in ['East Whittier', 'Val Verde', 'Citrus', 'Angeles Crest']]),
]
WARM = [MATCHES,
        {'query': 'I need to bring my dog.', 'filters': {'areas': ['Santa Monica']}},
        {'query': 'I need a kitchen with a stove to cook dinner.', 'filters': {'max_price': 250}},
        {'query': 'Free overnight parking for our car, please.', 'filters': {'areas': ['Long Beach']}},
        {'query': 'Our dog comes with us and we want to cook.', 'filters': {'guests': 2}}]


def post(payload):
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), method='POST',
                                 headers={'content-type': 'application/json', 'Origin': ORIGIN})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=150) as r:
            body, code, cors = json.load(r), r.status, r.headers.get('access-control-allow-origin')
    except urllib.error.HTTPError as e:
        body, code, cors = json.loads(e.read() or b'{}'), e.code, e.headers.get('access-control-allow-origin')
    return code, body, time.perf_counter() - start, cors


failures = []
print('### v30 smoke test\n')

code, body, cold, cors = post(MATCHES)
print(f'- Cold request: HTTP {code} in **{cold:.1f} s**, status `{body.get("status")}`')
if code != 200 or body.get('status') != 'matches':
    failures.append(f'cold request: HTTP {code} {body.get("reason")} {body.get("status")}')
if cors != ORIGIN:
    failures.append(f'CORS header was {cors!r}')
missing = sorted({f for item in body.get('results', []) for f in FIELDS if f not in item})
print(f'- Listing fields for the other tabs: {"all present" if not missing else "MISSING " + ", ".join(missing)}')
if missing:
    failures.append('missing listing fields: ' + ', '.join(missing))

times, model_s = [], []
for i in range(20):
    code, body, t, _ = post(WARM[i % len(WARM)])
    if code != 200:
        failures.append(f'warm request {i + 1}: HTTP {code}')
    times.append(t)
    if body.get('elapsed_seconds') is not None:
        model_s.append(body['elapsed_seconds'])
q = statistics.quantiles(times, n=20)
print(f'- Warm, 20 requests (round trip from the GitHub runner): p50 **{statistics.median(times):.2f} s**, '
      f'p95 **{q[18]:.2f} s**, max {max(times):.2f} s')
if model_s:
    print(f'- Time inside the engine (elapsed_seconds): median {statistics.median(model_s):.2f} s, max {max(model_s):.2f} s')

print('\n| Expected status | Got | HTTP | Results | English message |\n|---|---|---|---|---|')
for expected, payloads in STATUS_TESTS:
    got = None
    for payload in payloads:
        code, body, t, _ = post(payload)
        got = body.get('status')
        if got == expected:
            break
    ok = '✅' if got == expected else '❌'
    print(f'| {expected} | {ok} `{got}` | {code} | {len(body.get("results", []))} | {body.get("message", "")[:80]} |')
    if got != expected:
        failures.append(f'expected {expected}, got {got}')

if failures:
    print('\n**Failures:** ' + '; '.join(failures))
    sys.exit(1)
print('\nAll checks passed.')
