"""Loopback-only demo: serve web/ and POST /api/search with the learned model."""
import argparse
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
import json
from pathlib import Path
from urllib.parse import urlsplit

import torch

from learned_search.engine import SearchEngine

MAX_BODY_BYTES = 8192


def parse_search_request(payload):
    if not isinstance(payload, dict):
        raise ValueError('Expected a JSON object.')
    query = payload.get('query')
    if not isinstance(query, str) or not query.strip() or len(query) > 1000:
        raise ValueError('Enter a query between 1 and 1000 characters.')
    if payload.get('filters') not in (None, {}):
        raise ValueError('Structured filters are not implemented; no filters were applied.')
    return query.strip()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, engine, **kwargs):
        self.engine = engine
        super().__init__(*args, **kwargs)

    def respond(self, status, body):
        encoded = json.dumps(body, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_POST(self):
        if urlsplit(self.path).path != '/api/search':
            return self.respond(404, {'ok': False, 'reason': 'not_found'})
        # This demo is same-origin and loopback-only, not a public production API.
        expected_host = f'127.0.0.1:{self.server.server_port}'
        if self.headers.get('Host') not in (expected_host, f'localhost:{self.server.server_port}'):
            return self.respond(403, {'ok': False, 'reason': 'invalid_host'})
        origin = self.headers.get('Origin')
        if origin and origin not in (f'http://{expected_host}', f'http://localhost:{self.server.server_port}'):
            return self.respond(403, {'ok': False, 'reason': 'cross_origin'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY_BYTES:
                raise ValueError('Invalid request size.')
            if self.headers.get_content_type() != 'application/json':
                raise ValueError('Use application/json.')
            query = parse_search_request(json.loads(self.rfile.read(length)))
            result = self.engine.search(query)
        except (ValueError, UnicodeError) as error:
            return self.respond(400, {'ok': False, 'reason': str(error)})
        except Exception:
            return self.respond(500, {'ok': False, 'reason': 'Search failed. Check the local service log.'})
        self.respond(200, {'ok': True, **result})

    def log_message(self, format, *args):
        # Do not log search query strings.
        return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', required=True)
    parser.add_argument('--base-model', required=True)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    torch.set_num_threads(4)
    engine = SearchEngine(args.bundle, args.base_model)
    web = Path(__file__).resolve().parents[2] / 'web'
    handler = partial(Handler, engine=engine, directory=str(web))
    server = HTTPServer(('127.0.0.1', args.port), handler)
    print(f'Learned search ready: http://127.0.0.1:{args.port}/app/#search', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
