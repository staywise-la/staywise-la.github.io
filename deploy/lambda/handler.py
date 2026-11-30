"""AWS Lambda entry point for the learned search (Function URL, payload format 2.0).

Same request and response contract as modules/1_search/serve_learned_search.py:
POST /api/search with {"query": "...", "filters": {}}.
CORS is handled by the Function URL configuration (only the GitHub Pages origin).
Query text is never logged.
"""
import base64
import json
import os

import torch

from learned_search.engine import SearchEngine
from serve_learned_search import MAX_BODY_BYTES, parse_search_request

MODEL_DIR = os.environ.get('MODEL_DIR', '/opt/model')
torch.set_num_threads(int(os.environ.get('TORCH_THREADS', '2')))

# Loaded on the first request rather than at import time: Lambda limits the init
# phase to about 10 seconds, and importing torch plus loading the models can take longer.
_engine = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = SearchEngine(f'{MODEL_DIR}/serving_cross_encoder_v6', f'{MODEL_DIR}/minilm-local')
    return _engine


def respond(status, body):
    return {
        'statusCode': status,
        'headers': {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store'},
        'body': json.dumps(body, ensure_ascii=False, allow_nan=False),
    }


def handler(event, context):
    method = event.get('requestContext', {}).get('http', {}).get('method')
    path = '/' + '/'.join(p for p in event.get('rawPath', '').split('/') if p)
    if method != 'POST' or path != '/api/search':
        return respond(404, {'ok': False, 'reason': 'not_found'})
    headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
    try:
        body = event.get('body') or ''
        raw = base64.b64decode(body) if event.get('isBase64Encoded') else body.encode('utf-8')
        if not 0 < len(raw) <= MAX_BODY_BYTES:
            raise ValueError('Invalid request size.')
        if headers.get('content-type', '').split(';')[0].strip() != 'application/json':
            raise ValueError('Use application/json.')
        query = parse_search_request(json.loads(raw))
        result = get_engine().search(query)
    except (ValueError, UnicodeError) as error:
        return respond(400, {'ok': False, 'reason': str(error)})
    except Exception as error:  # log the error type only, never the query
        print(f'search failed: {type(error).__name__}', flush=True)
        return respond(500, {'ok': False, 'reason': 'Search failed.'})
    return respond(200, {'ok': True, **result})
