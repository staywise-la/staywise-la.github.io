"""Package trusted local v6 artifacts; do not commit the resulting bundle."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pickle
import shutil

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault('DATA_DIR', str(ROOT / 'data'))
from airbnb.load import load_processed
from learned_search.engine import validate_catalog
from learned_search.model import LABELS


def export(source, base_model, destination):
    source, base_model, destination = map(Path, (source, base_model, destination))
    if destination.exists():
        raise ValueError('Choose a new output directory; existing bundles are preserved.')
    old = source / 'processed_v3'
    selected = pd.read_parquet(old / 'test.parquet', columns=['id', 'input_text', 'snapshot_date'])
    dates = selected.snapshot_date.astype(str).unique()
    if len(dates) != 1:
        raise ValueError('Expected one snapshot in the evaluated catalog.')
    # Authoritative listing fields come through the shared team loader.
    listings = load_processed('listings', snapshots=dates[0]).copy()
    listings['id'] = listings.id.astype(str)
    current = listings.set_index('id').loc[selected.id.astype(str)]
    catalog = []
    mapping = {'name': 'name_clean', 'neighbourhood': 'neighbourhood_cleansed',
               'room_type': 'room_type', 'accommodates': 'accommodates', 'bedrooms': 'bedrooms',
               'price': 'price_num', 'min_nights': 'minimum_nights', 'rating': 'review_scores_rating',
               'n_reviews': 'number_of_reviews', 'picture_url': 'picture_url', 'listing_url': 'listing_url'}
    for reference, (listing_id, row) in zip(selected.itertuples(), current.iterrows()):
        generic = False if pd.isna(row.desc_is_generic) else bool(row.desc_is_generic)
        text = row.name_clean if generic else row.text
        bookable = False if pd.isna(row.is_bookable_next_year) else bool(row.is_bookable_next_year)
        if pd.isna(text) or text != reference.input_text or not bookable:
            raise ValueError('Processed data changed; rebuild and re-evaluate before exporting.')
        item = {'id': str(listing_id), 'text': text, 'is_bookable_next_year': True}
        for target, column in mapping.items():
            value = row.get(column)
            item[target] = None if pd.isna(value) else value.item() if isinstance(value, np.generic) else value
        catalog.append(item)
    validate_catalog(catalog)
    embeddings = np.load(old / 'test_embeddings.npy', allow_pickle=False)
    prototypes = np.load(old / 'prototype_embeddings.npy', allow_pickle=False)
    # This converter reads only the author's already-trained local pickle.
    # The serving bundle uses plain numeric coefficients and never unpickles.
    with (source / 'generalization_v4/strict_dense_model.pkl').open('rb') as stream:
        heads = pickle.load(stream)['models']
    if any(list(m.classes_) != [0, 1] for m in heads):
        raise ValueError('Expected binary attribute heads with class order [0, 1].')
    destination.mkdir(parents=True)
    (destination / 'catalog.json').write_text(json.dumps(catalog, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    np.savez_compressed(destination / 'retrieval.npz', embeddings=embeddings, prototypes=prototypes,
                        coef=np.concatenate([m.coef_ for m in heads]),
                        intercept=np.concatenate([m.intercept_ for m in heads]))
    shutil.copy2(source / 'contrast_v6/cross_encoder.pt', destination / 'cross_encoder.pt')
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    base_files = ['config.json', 'model.safetensors', 'tokenizer.json', 'tokenizer_config.json', 'vocab.txt']
    manifest = {'schema_version': 1, 'model': 'minilm-cross-encoder-v6', 'labels': list(LABELS),
                'snapshot': dates[0], 'corpus_size': len(catalog), 'candidate_pool': 'union of top 30 learned attribute + top 30 dense',
                'sha256': {name: sha(destination / name) for name in ['catalog.json', 'retrieval.npz', 'cross_encoder.pt']},
                'base_model_sha256': {name: sha(base_model / name) for name in base_files},
                'selection': 'User-requested best learned ranker on inspected v6 challenge; post-test model choice, not fresh validation.',
                'checkpoint_epoch': 2, 'max_pair_tokens': 384}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='Local processed/search experiment folder')
    parser.add_argument('--base-model', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(export(args.source, args.base_model, args.output), indent=2))
