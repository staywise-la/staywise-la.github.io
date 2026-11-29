"""First-stage learned attribute retrieval + dense retrieval, then cross-encoding.

The portable bundle contains numeric logistic coefficients, never pickle objects.
Only query and title/description text enter the cross-encoder. Attributes are not
appended to text or used as oracle filters.
"""
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from scipy.special import expit, softmax

from .model import CrossEncoder, LABELS


def checked_manifest(directory):
    directory = Path(directory)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema_version') != 1 or manifest.get('labels') != list(LABELS):
        raise ValueError('Unsupported search bundle or class order.')
    for name in ('catalog.json', 'retrieval.npz', 'cross_encoder.pt'):
        path = directory / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if manifest['sha256'].get(name) != digest:
            raise ValueError(f'Bundle checksum mismatch: {name}')
    return manifest


def candidate_indices(embeddings, attribute_probabilities, prototypes, query, count=30):
    weights = softmax(query @ prototypes.T / .05)
    learned = attribute_probabilities @ weights
    dense = embeddings @ query
    # Match the evaluated v6 candidate union. Final ranking is always learned.
    return np.array(sorted(set(np.argsort(-learned)[:count]) |
                           set(np.argsort(-dense)[:count])), dtype=int)


def validate_catalog(catalog):
    ids = [r['id'] for r in catalog]
    if not ids or any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Catalog must have unique, nonempty string IDs.')
    if any(not isinstance(r.get('text'), str) or not r['text'].strip() for r in catalog):
        raise ValueError('Every listing needs nonempty title/description text.')
    if any(r.get('is_bookable_next_year') is not True for r in catalog):
        raise ValueError('Search catalog must contain only bookable listings.')


class SearchEngine:
    def __init__(self, bundle, base_model):
        from sentence_transformers import SentenceTransformer

        self.manifest = checked_manifest(bundle)
        base_model = Path(base_model)
        for name, digest in self.manifest['base_model_sha256'].items():
            if Path(name).name != name or hashlib.sha256((base_model / name).read_bytes()).hexdigest() != digest:
                raise ValueError('Base model/tokenizer differs from the exported checkpoint.')
        bundle = Path(bundle)
        self.catalog = json.loads((bundle / 'catalog.json').read_text(encoding='utf-8'))
        validate_catalog(self.catalog)
        with np.load(bundle / 'retrieval.npz', allow_pickle=False) as arrays:
            self.embeddings = arrays['embeddings']
            self.prototypes = arrays['prototypes']
            coef, intercept = arrays['coef'], arrays['intercept']
        if (self.embeddings.shape != (len(self.catalog), 384) or
                self.prototypes.shape != (30, 384) or coef.shape != (30, 384) or intercept.shape != (30,)):
            raise ValueError('Inconsistent bundle dimensions.')
        if not all(np.isfinite(x).all() for x in (self.embeddings, self.prototypes, coef, intercept)):
            raise ValueError('Non-finite retrieval parameters.')
        self.attribute_probabilities = expit(self.embeddings @ coef.T + intercept)
        self.encoder = SentenceTransformer(str(base_model), local_files_only=True)
        self.encoder.max_seq_length = 128
        self.ranker = CrossEncoder(base_model, bundle / 'cross_encoder.pt')

    def search(self, query, limit=10):
        if not isinstance(query, str) or not query.strip() or len(query) > 1000:
            raise ValueError('Enter a query between 1 and 1000 characters.')
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 10:
            raise ValueError('limit must be an integer from 1 to 10.')
        query = query.strip()
        # Check before first-stage encoding, so an overlong query cannot silently truncate.
        if len(self.ranker.tokenizer.encode(query, add_special_tokens=False)) > 96:
            raise ValueError('Please shorten the query to at most 96 model tokens.')
        start = time.perf_counter()
        embedding = self.encoder.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        candidates = candidate_indices(self.embeddings, self.attribute_probabilities, self.prototypes, embedding)
        rows = [self.catalog[i] for i in candidates]
        scores = self.ranker.predict(query, [r['text'] for r in rows])
        order = sorted(range(len(rows)), key=lambda i: (-float(scores[i, 0]), rows[i]['id']))[:limit]
        results = []
        for i in order:
            label = LABELS[int(scores[i].argmax())]
            results.append({'listing_id': rows[i]['id'], 'listing': rows[i], 'score': float(scores[i, 0]),
                            'evidence_label': label, 'class_scores': dict(zip(LABELS, map(float, scores[i]))),
                            'why': {'supported': 'Model-ranked match; confirm the house rules.',
                                    'contradicted': 'Potential conflict with your request; check the description.',
                                    'unknown': 'The description may not confirm all your requirements.'}[label]})
        return {'results': results, 'parsed': {}, 'model': 'minilm-cross-encoder-v6',
                'snapshot': self.manifest['snapshot'], 'corpus_size': len(self.catalog),
                'candidate_count': len(rows), 'ms': round((time.perf_counter() - start) * 1000),
                'notice': 'Experimental AI-trained ranking; scores are not verified facts or calibrated confidence.'}
