"""AWS Lambda entry point for the v30 integrated search (Function URL, payload format 2.0).

Uses Arfiace's staywise_release.load_search() without changing his code.
The engine writes a SQLite score cache into its bundle folder, and Lambda can
only write to /tmp. So at startup we build this tree under /tmp:

    /tmp/staywise/staywise_release.py           copy of the 8-line entry point
    /tmp/staywise/modules/1_search  ->  /var/task/modules/1_search      (symlink)
    /tmp/staywise/data/models/minilm-local  ->  /opt/model/minilm-local (symlink)
    /tmp/staywise/data/processed/search/serving_integrated_v30/  real folder,
        one symlink per model file, so the cache file is created here

staywise_release.py finds its code and data next to itself, so loading the copy
from /tmp makes it use this tree. CORS is handled by the Function URL settings.
Query text is never logged.
"""
import base64
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

MODEL_DIR = Path(os.environ.get('MODEL_DIR', '/opt/model'))
CODE_DIR = Path(os.environ.get('LAMBDA_TASK_ROOT', '/var/task'))
WORK_DIR = Path('/tmp/staywise')
BUNDLE = 'serving_integrated_v30'
MAX_BODY_BYTES = 16384
ALLOWED_KEYS = {'query', 'filters', 'semantic_override', 'limit'}

# English text for each status. His original messages stay in `issues` and `notes`.
STATUS_MESSAGES = {
    'matches': 'These listings meet your hard filters, and their descriptions support what you asked for. '
               'Check the description and house rules before booking.',
    'needs_clarification': 'We could not fully understand this request. Please rephrase it or adjust the filters. '
                           'The model can check three needs: bringing a dog, a kitchen with a stove, '
                           'and free overnight parking.',
    'no_hard_matches': 'No listings meet these hard filters (area, price, guests, bedrooms, nights or room type). '
                       'Try relaxing one of them.',
    'no_confident_matches': 'Some listings meet your hard filters, but the model is not confident that any description '
                            'supports what you asked for. This does not mean no such listing exists.',
}

# Fields the other website tabs read from each listing, with their types.
LISTING_FIELDS = {
    'id': str, 'name': str, 'text': str, 'neighbourhood': str, 'room_type': str,
    'accommodates': int, 'bedrooms': int, 'price': float, 'min_nights': int,
    'rating': float, 'n_reviews': int, 'is_bookable_next_year': bool,
}

_engine = None


def build_work_dir():
    """Create the /tmp tree described above (idempotent within one container)."""
    bundle_src = MODEL_DIR / BUNDLE
    bundle_dst = WORK_DIR / 'data/processed/search' / BUNDLE
    bundle_dst.mkdir(parents=True, exist_ok=True)
    for f in bundle_src.iterdir():
        link = bundle_dst / f.name
        if not link.exists():
            link.symlink_to(f)
    links = {
        WORK_DIR / 'modules/1_search': CODE_DIR / 'modules/1_search',
        WORK_DIR / 'data/models/minilm-local': MODEL_DIR / 'minilm-local',
    }
    for link, target in links.items():
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            link.symlink_to(target, target_is_directory=True)
    shutil.copyfile(CODE_DIR / 'staywise_release.py', WORK_DIR / 'staywise_release.py')


def get_engine():
    # Loaded on the first request: Lambda limits the init phase to about 10 seconds.
    global _engine
    if _engine is None:
        build_work_dir()
        spec = importlib.util.spec_from_file_location('staywise_release', WORK_DIR / 'staywise_release.py')
        release = importlib.util.module_from_spec(spec)
        sys.modules['staywise_release'] = release
        spec.loader.exec_module(release)
        _engine = release.load_search()
    return _engine


def to_type(value, kind):
    if value is None or value == '':
        return None
    if kind is bool:
        return value if isinstance(value, bool) else str(value).strip().lower() == 'true'
    try:
        return kind(float(value)) if kind is int else kind(value)
    except (TypeError, ValueError):
        return None


def listing_fields(item, engine):
    """Make sure a result carries every field the other tabs need, with JSON types."""
    record = engine.records.get(str(item.get('id')), {})
    for key, kind in LISTING_FIELDS.items():
        value = item.get(key, record.get(key))
        item[key] = to_type(value, kind)
    return item


def respond(status, body):
    return {
        'statusCode': status,
        'headers': {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store'},
        'body': json.dumps(body, ensure_ascii=False, allow_nan=False, default=str),
    }


def bad_request(error):
    return respond(400, {
        'ok': False, 'reason': 'invalid_request',
        'message': 'The search request could not be processed. Check the filters and keep the request short.',
        'original_message': str(error),
    })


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
        payload = json.loads(raw)
        if not isinstance(payload, dict) or set(payload) - ALLOWED_KEYS:
            raise ValueError('Unknown request fields.')
        if not isinstance(payload.get('query', ''), str):
            raise ValueError('query must be text.')
        payload.setdefault('limit', 10)
        engine = get_engine()
        result = engine.search(**payload)
    except (ValueError, UnicodeError) as error:
        return bad_request(error)
    except Exception as error:  # log the error type only, never the query
        print(f'search failed: {type(error).__name__}', flush=True)
        return respond(500, {'ok': False, 'reason': 'search_failed', 'message': 'Search failed. Please try again.'})
    for item in result.get('results', []) + result.get('needs_verification', []):
        listing_fields(item, engine)
    status = result.get('status')
    return respond(200, {
        'ok': True,
        'status': status,
        'message': STATUS_MESSAGES.get(status, 'Search finished.'),
        'original_messages': {'issues': result.get('issues', []), 'notes': result.get('notes', [])},
        **result,
    })
