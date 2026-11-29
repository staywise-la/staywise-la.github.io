"""Reproduce the v6 cross-encoder from separately supplied AI training labels.

No test data argument: checkpoint selection uses validation only. Training rows
contain query, provided_text, label, and source_group or listing_id. Synthetic
training data must identify origin='synthetic_authored_training_only'.
"""
import argparse
import json
from pathlib import Path
import random

import numpy as np
import torch
from sklearn.metrics import f1_score
from transformers import AutoTokenizer

from airbnb.config import RANDOM_SEED
from airbnb.evaluate import precision_at_k, ndcg_at_k
from learned_search.model import LABELS, PairClassifier, tokenize


def validate_splits(train, validation):
    for rows in (train, validation):
        if not rows:
            raise ValueError('Training and validation must both be nonempty.')
        for row in rows:
            if (row.get('label') not in LABELS or not isinstance(row.get('query'), str) or
                    not row['query'].strip() or not isinstance(row.get('provided_text'), str) or
                    not row['provided_text'].strip() or not (row.get('source_group') or row.get('listing_id'))):
                raise ValueError('Invalid annotation record.')
    if any(row.get('origin') == 'synthetic_authored_training_only' for row in validation):
        raise ValueError('Validation must contain real examples only.')
    groups = lambda rows: {r.get('source_group') or r['listing_id'] for r in rows}
    text = lambda rows: {' '.join(r['provided_text'].lower().split()) for r in rows}
    ids = lambda rows: {r['listing_id'] for r in rows if r.get('listing_id')}
    hosts = lambda rows: {h for r in rows for h in r.get('hosts', [])}
    if groups(train) & groups(validation) or text(train) & text(validation) or ids(train) & ids(validation) or hosts(train) & hosts(validation):
        raise ValueError('Training and validation overlap; keep paraphrases/hosts/documents in one split.')
    if {r['query'] for r in train} & {r['query'] for r in validation}:
        raise ValueError('Training and validation query wording overlaps.')
    if set(r['label'] for r in train) != set(LABELS):
        raise ValueError('Training must include all three labels.')


def validation_metrics(rows, probabilities):
    precisions, ndcgs = [], []
    for query in sorted({r['query'] for r in rows}):
        indices = [i for i, r in enumerate(rows) if r['query'] == query]
        ranked = sorted(indices, key=lambda i: (-float(probabilities[i, 0]), rows[i].get('pair_id', str(i))))
        relevant = {i: 1 for i in indices if rows[i]['label'] == 'supported'}
        precisions.append(precision_at_k(ranked, relevant, 3))
        if relevant:
            ndcgs.append(ndcg_at_k(ranked, relevant, 3))
    y = [LABELS.index(r['label']) for r in rows]
    return {'support_at_3': float(np.mean(precisions)),
            'ndcg_at_3': float(np.mean(ndcgs)) if ndcgs else None,
            'macro_f1': float(f1_score(y, probabilities.argmax(1), labels=[0, 1, 2], average='macro', zero_division=0))}


def train_model(train, validation, base_model, output, seed=RANDOM_SEED + 6):
    validate_splits(train, validation)
    output = Path(output)
    if output.exists():
        raise ValueError('Choose a new output directory; existing experiments are preserved.')
    output.mkdir(parents=True)
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(str(base_model), local_files_only=True)
    model = PairClassifier(base_model)
    optimizer = torch.optim.AdamW([
        {'params': [p for p in model.encoder.parameters() if p.requires_grad], 'lr': 2e-5},
        {'params': model.head.parameters(), 'lr': 3e-4}], weight_decay=.01)
    y = np.array([LABELS.index(r['label']) for r in train])
    loss_fn = torch.nn.CrossEntropyLoss(weight=torch.tensor(len(y) / (3 * np.bincount(y, minlength=3)), dtype=torch.float32))
    history, best = [], None
    for epoch in range(1, 5):
        model.train(); order = np.random.permutation(len(train)); losses = []
        for start in range(0, len(train), 8):
            indices = order[start:start + 8]; batch = [train[i] for i in indices]
            inputs = tokenize(tokenizer, [r['query'] for r in batch], [r['provided_text'] for r in batch])
            optimizer.zero_grad()
            loss = loss_fn(model(inputs), torch.tensor(y[indices], dtype=torch.long))
            loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); optimizer.step()
            losses.append(float(loss.detach()))
        model.eval(); predictions = []
        with torch.inference_mode():
            for start in range(0, len(validation), 8):
                batch = validation[start:start + 8]
                inputs = tokenize(tokenizer, [r['query'] for r in batch], [r['provided_text'] for r in batch])
                predictions.append(torch.softmax(model(inputs), dim=1).numpy())
        metrics = validation_metrics(validation, np.concatenate(predictions))
        entry = {'epoch': epoch, 'loss': float(np.mean(losses)), 'validation': metrics}
        history.append(entry)
        key = (metrics['support_at_3'], metrics['macro_f1'])
        if best is None or key > best:
            best = key
            torch.save(model.state_dict(), output / 'cross_encoder.pt')
            (output / 'selected_checkpoint.json').write_text(json.dumps(entry, indent=2), encoding='utf-8')
        (output / 'history.json').write_text(json.dumps(history, indent=2), encoding='utf-8')
        print(json.dumps(entry), flush=True)
    (output / 'config.json').write_text(json.dumps({'seed': seed, 'project_seed': RANDOM_SEED, 'labels': LABELS,
        'epochs': 4, 'training_pairs': len(train), 'validation_pairs': len(validation),
        'note': 'Seed offset +6 reproduces the frozen v6 experiment; no test-based tuning.'}, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--train', type=Path, required=True)
    parser.add_argument('--validation', type=Path, required=True)
    parser.add_argument('--base-model', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    train_model(json.loads(args.train.read_text(encoding='utf-8')),
                json.loads(args.validation.read_text(encoding='utf-8')), args.base_model, args.output)
