"""No dataset, downloaded model, or network needed for these integration tests."""
import importlib.util
import json
from pathlib import Path
import sys
import threading
from functools import partial
from http.client import HTTPConnection
from http.server import HTTPServer

import numpy as np
import pytest
import torch

SEARCH = Path(__file__).resolve().parents[1] / 'modules/1_search'
sys.path.insert(0, str(SEARCH))
from learned_search.engine import candidate_indices, checked_manifest, validate_catalog
from learned_search.model import CrossEncoder
from serve_learned_search import Handler, parse_search_request
from train_learned_search import validate_splits, validation_metrics


def record(label='supported', group='a', query='Can I bring a dog?'):
    return {'label': label, 'source_group': group, 'query': query,
            'provided_text': 'Dogs welcome in unit ' + group, 'origin': 'real_listing_ai_annotation'}


def test_candidate_union_keeps_both_retrieval_sources():
    embeddings = np.array([[1., 0.], [0., 1.], [.5, .5]])
    probabilities = np.array([[.1, .1], [.9, .9], [.5, .5]])
    actual = candidate_indices(embeddings, probabilities, np.eye(2), np.array([1., 0.]), count=1)
    assert actual.tolist() == [0, 1]


def test_catalog_rejects_numeric_ids_and_unbookable_records():
    good = {'id': '9007199254740993', 'text': 'A full kitchen.', 'is_bookable_next_year': True}
    validate_catalog([good])
    for bad in [dict(good, id=9007199254740993), dict(good, is_bookable_next_year=False)]:
        with pytest.raises(ValueError): validate_catalog([bad])
    with pytest.raises(ValueError): validate_catalog([good, good])


def test_bundle_detects_modified_files(tmp_path):
    (tmp_path / 'catalog.json').write_text('[]', encoding='utf-8')
    (tmp_path / 'manifest.json').write_text(json.dumps({'schema_version': 1,
        'labels': ['supported', 'contradicted', 'unknown'], 'sha256': {'catalog.json': 'not-the-hash'}}))
    with pytest.raises(ValueError, match='checksum'): checked_manifest(tmp_path)


def test_validation_isolation_and_three_class_target():
    train = [record(label, str(i)) for i, label in enumerate(['supported', 'contradicted', 'unknown'])]
    val = [record(group='new', query='My dog is coming too.')]
    validate_splits(train, val)
    with pytest.raises(ValueError, match='overlap'): validate_splits(train, [dict(val[0], source_group='0')])
    with pytest.raises(ValueError, match='real'): validate_splits(train, [dict(val[0], origin='synthetic_authored_training_only')])
    with pytest.raises(ValueError, match='three'): validate_splits(train[:2], val)


def test_validation_metrics_keep_unknown_and_contradiction_distinct():
    rows = [record(label, str(i)) for i, label in enumerate(['supported', 'contradicted', 'unknown'])]
    result = validation_metrics(rows, np.eye(3))
    assert result['support_at_3'] == 1/3
    assert result['macro_f1'] == 1
    assert result['ndcg_at_3'] == 1


@pytest.mark.parametrize('payload', [None, [], {}, {'query': ''}, {'query': 'a'*1001}, {'query': 'dogs', 'filters': {'pets': True}}])
def test_request_rejects_invalid_or_unimplemented_filters(payload):
    with pytest.raises(ValueError): parse_search_request(payload)


def test_model_batching_and_class_order_without_download():
    class Tokenizer:
        def encode(self, *args, **kwargs): return [1, 2]
        def __call__(self, queries, texts, **kwargs): return {'input_ids': torch.arange(len(texts))[:, None]}
    class Model:
        def __call__(self, inputs): return torch.tensor([[4., 1., 0.]] * len(inputs['input_ids']))
    ranker = CrossEncoder.__new__(CrossEncoder)
    ranker.tokenizer = Tokenizer(); ranker.model = Model(); ranker.batch_size = 2
    scores = ranker.predict('dog', ['one', 'two', 'three'])
    assert scores.shape == (3, 3)
    assert np.allclose(scores.sum(1), 1)
    assert (scores.argmax(1) == 0).all()
    assert ranker.predict('dog', []).shape == (0, 3)


def test_http_contract_and_origin_boundary(tmp_path):
    class Engine:
        def search(self, query): return {'model': 'minilm-cross-encoder-v6', 'results': [], 'query': query}
    server = HTTPServer(('127.0.0.1', 0), partial(Handler, engine=Engine(), directory=str(tmp_path)))
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        conn.request('POST', '/api/search', json.dumps({'query': ' dog ', 'filters': {}}), {'Content-Type': 'application/json'})
        response = conn.getresponse(); body = json.loads(response.read())
        assert response.status == 200 and body['ok'] and body['query'] == 'dog'
        conn.close()
        conn = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        conn.request('POST', '/api/search', '{}', {'Content-Type': 'application/json', 'Origin': 'https://unrelated.example'})
        response = conn.getresponse(); response.read()
        assert response.status == 403
        conn.close()
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=5)
