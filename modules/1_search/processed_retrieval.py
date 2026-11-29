"""Grouped, supervised retrieval using the team's processed data.

Only name/description enter document features. Training attributes are weak
targets (False = unlisted); held-out attributes are used only for scoring.
No price/location oracle, review text, amenity strings or ID features are used.
"""
from __future__ import annotations
import argparse, hashlib, json, os, pickle, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.setdefault('DATA_DIR', str(ROOT / 'data'))
from airbnb.load import load_processed
from airbnb.config import RANDOM_SEED
from airbnb.evaluate import per_query_scores, bootstrap_ci
from processed_queries import PROTOTYPES, queries

OUT = Path(os.environ['DATA_DIR']) / 'processed/search/processed_v3'
ATTRS = list(PROTOTYPES)

def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')

def read(name):
    return json.loads((OUT / name).read_text(encoding='utf-8'))

def component_ids(frame):
    """Union listing IDs across time AND exact descriptions across every date.

    desc_dup_group numbers are quarter-local, so cannot be global split keys.
    Missing descriptions never connect otherwise unrelated listings.
    """
    ids = sorted(set(frame.id.astype(str)))
    parent = {x: x for x in ids}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    seen = {}
    for lid, desc in zip(frame.id.astype(str), frame.description_clean.fillna('')):
        if not desc.strip():
            continue
        if desc in seen:
            a, b = find(lid), find(seen[desc])
            parent[max(a, b)] = min(a, b)
        else:
            seen[desc] = lid
    return {x: find(x) for x in ids}

def split_for(component):
    value = int(hashlib.sha256(('6740:' + component).encode()).hexdigest()[:8], 16) % 100
    return 'train' if value < 70 else 'validation' if value < 85 else 'test'

def prepare():
    listings, attrs = load_processed('listings'), load_processed('listing_attributes')
    assert len(listings) == len(attrs) == 179205
    assert not listings.duplicated(['id', 'snapshot_date']).any()
    assert not attrs.duplicated(['listing_id', 'snapshot_date']).any()
    frame = listings.merge(attrs, left_on=['id', 'snapshot_date'],
                           right_on=['listing_id', 'snapshot_date'], validate='one_to_one')
    assert len(frame) == len(listings) and frame[ATTRS].notna().all().all()
    frame['id'] = frame.id.astype(str)
    frame['snapshot_date'] = frame.snapshot_date.astype(str)
    components = component_ids(frame)
    frame['component'] = frame.id.map(components)
    frame['split'] = frame.component.map(split_for)
    # Generic descriptions carry no listing-specific evidence; preserve title.
    frame['input_text'] = frame.text.fillna('')
    generic = frame.desc_is_generic.fillna(False)
    frame.loc[generic, 'input_text'] = frame.loc[generic, 'name_clean'].fillna('')
    audit = {'rows': len(frame), 'listing_ids': frame.id.nunique(),
             'components': len(set(components.values())),
             'largest_component_ids': int(pd.Series(components).value_counts().max()),
             'generic_rows': int(generic.sum()), 'splits': {}}
    sets = {}
    for split, dates in [('train', ['2025-12-04', '2026-03-16']),
                         ('validation', ['2026-06-15']), ('test', ['2026-09-14'])]:
        sub = frame[frame.split.eq(split) & frame.snapshot_date.isin(dates)
                    & frame.is_bookable_next_year.fillna(False)
                    & frame.input_text.str.strip().ne('')].copy()
        # One available historical row per training ID, then one deterministic
        # representative per exact description. Labels come from that actual row.
        sub = sub.sort_values(['snapshot_date', 'id']).drop_duplicates('id', keep='last')
        sub['answer_group'] = [hashlib.sha256(d.encode()).hexdigest() if d.strip() else 'id:' + i
                               for d, i in zip(sub.description_clean.fillna(''), sub.id)]
        before = len(sub)
        sub = sub.sort_values('id').drop_duplicates('answer_group').reset_index(drop=True)
        sets[split] = set(sub.component)
        cols = ['id', 'snapshot_date', 'component', 'answer_group', 'input_text',
                'name_clean', 'neighbourhood_cleansed', 'listing_url', 'desc_is_generic'] + ATTRS
        OUT.mkdir(parents=True, exist_ok=True)
        sub[cols].to_parquet(OUT / f'{split}.parquet', index=False)
        audit['splits'][split] = {'documents': len(sub), 'duplicate_answers_removed': before-len(sub),
            'listed_prevalence': {a: float(sub[a].mean()) for a in ATTRS}}
    assert not (sets['train'] & sets['validation'] or sets['train'] & sets['test'] or sets['validation'] & sets['test'])
    save('data_audit.json', audit)
    save('validation_queries.json', queries('validation'))
    save('test_queries.json', queries('test'))
    save('protocol.json', {'seed': RANDOM_SEED, 'features': ['name_clean', 'description_clean'],
        'targets': ATTRS, 'split': 'ID + all-quarter exact-description connected components, hash 70/15/15',
        'train_dates': ['2025-12-04', '2026-03-16'], 'validation_date': '2026-06-15',
        'test_date': '2026-09-14', 'classifiers': 'L2 logistic regression C=1 per attribute; no class weights',
        'query_mapping': 'frozen MiniLM cosine softmax over 30 fixed prototypes, temperature 0.05',
        'selection': 'validation nDCG@10; dense/TF-IDF classifier, mix alpha in [0,0.5,1]',
        'false_label': 'not listed, not confirmed absent', 'test_query_authorship': 'assistant, 12 intent families x 3 paraphrases',
        'reviews': 'not used in this controlled name+description experiment'})
    print(json.dumps(audit, indent=2), flush=True)

def load_split(split, columns=None):
    return pd.read_parquet(OUT / f'{split}.parquet', columns=columns)

def encoder():
    import torch
    from sentence_transformers import SentenceTransformer
    torch.set_num_threads(8)
    model = SentenceTransformer(str(Path(os.environ['DATA_DIR']) / 'models/minilm-local'), local_files_only=True)
    model.max_seq_length = 128
    return model

def encode_texts(model, texts):
    """Mean of normalized overlapping token chunks; no long-text truncation."""
    passages, owners = [], []
    for i, text in enumerate(texts):
        tokens = model.tokenizer.encode(text, add_special_tokens=False)
        for start in range(0, max(1, len(tokens)), 96):
            passages.append(model.tokenizer.decode(tokens[start:start+120]))
            owners.append(i)
            if start + 120 >= len(tokens):
                break
    embeddings = model.encode(passages, batch_size=64, normalize_embeddings=True,
                              show_progress_bar=True).astype('float32')
    result = np.zeros((len(texts), embeddings.shape[1]), dtype='float32')
    np.add.at(result, owners, embeddings)
    result /= np.maximum(np.linalg.norm(result, axis=1, keepdims=True), 1e-12)
    return result

def encode():
    model = encoder()
    # Digest covers all weights and text; changing a split/model invalidates cache.
    weight_hash = hashlib.sha256()
    for p in model.parameters():
        weight_hash.update(p.detach().cpu().numpy().tobytes())
    for split in ['train', 'validation', 'test']:
        texts = load_split(split).input_text.tolist()
        digest = hashlib.sha256((weight_hash.hexdigest()+'120/96/128'+json.dumps(texts)).encode()).hexdigest()
        tag = OUT / f'{split}_embeddings.sha256'
        path = OUT / f'{split}_embeddings.npy'
        if path.exists() and tag.exists() and tag.read_text() == digest:
            continue
        print(f'Encoding {split}: {len(texts)} documents', flush=True)
        np.save(path, encode_texts(model, texts))
        tag.write_text(digest)
    np.save(OUT / 'prototype_embeddings.npy', model.encode(list(PROTOTYPES.values()), normalize_embeddings=True))
    for split in ['validation', 'test']:
        np.save(OUT / f'{split}_queries.npy', model.encode([q['text'] for q in read(split+'_queries.json')], normalize_embeddings=True))

def train():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from threadpoolctl import threadpool_limits
    frame = load_split('train')
    vectorizer = TfidfVectorizer(ngram_range=(1,2), min_df=3, max_features=50000,
                                 sublinear_tf=True, strip_accents='unicode')
    tfidf = vectorizer.fit_transform(frame.input_text)
    dense = np.load(OUT / 'train_embeddings.npy')
    bundle = {'vectorizer': vectorizer, 'models': {}, 'attributes': ATTRS}
    training_report = {'documents':len(frame), 'dense_features':dense.shape[1],
                       'tfidf_features':tfidf.shape[1], 'C':1, 'models':{}}
    with threadpool_limits(limits=4):
        for family, x in [('dense', dense), ('tfidf', tfidf)]:
            models = []
            for a in ATTRS:
                y = frame[a].to_numpy(dtype=int)
                assert len(set(y)) == 2, f'No two classes for {a}'
                clf = LogisticRegression(C=1, max_iter=400, random_state=RANDOM_SEED)
                clf.fit(x, y)
                assert int(clf.n_iter_.max()) < 400, f'Not converged: {family}/{a}'
                models.append(clf)
            bundle['models'][family] = models
            training_report['models'][family] = {a:{'positive_rows':int(frame[a].sum()),
                'negative_unlisted_rows':int((~frame[a]).sum()),'iterations':int(m.n_iter_.max())}
                for a,m in zip(ATTRS,models)}
            print(f'Trained {family}: {len(models)} attributes', flush=True)
    with (OUT / 'model.pkl').open('wb') as f:
        pickle.dump(bundle, f)
    save('training_report.json',training_report)

def probabilities(bundle, family, frame, embeddings):
    x = embeddings if family == 'dense' else bundle['vectorizer'].transform(frame.input_text)
    return np.column_stack([m.predict_proba(x)[:,1] for m in bundle['models'][family]])

def query_weights(qemb, prototypes):
    logits = qemb @ prototypes.T / 0.05
    weights = np.exp(logits - logits.max(axis=1, keepdims=True))
    return weights / weights.sum(axis=1, keepdims=True)

def rank_percentiles(scores):
    from scipy.stats import rankdata
    # Ties receive equal rank, avoiding arbitrary ID-based BM25 tie preference.
    return rankdata(scores, axis=1) / scores.shape[1]

def bm25(texts, qs):
    from sklearn.feature_extraction.text import CountVectorizer
    vectorizer = CountVectorizer()  # Deliberately keep 'no'/'not'; still bag-of-words.
    counts = vectorizer.fit_transform(texts).astype(float).tocsc()
    lengths = np.asarray(counts.sum(axis=1)).ravel()
    df = np.diff(counts.indptr)
    idf = np.log(1 + (len(texts)-df+0.5)/(df+0.5))
    for j in range(counts.shape[1]):
        sl = slice(counts.indptr[j], counts.indptr[j+1])
        tf = counts.data[sl]
        counts.data[sl] = idf[j]*tf*2.5/(tf+1.5*(.25+.75*lengths[counts.indices[sl]]/lengths.mean()))
    return (vectorizer.transform(qs) @ counts.T).toarray()

def summarize(scores, frame, qs):
    ids = frame.id.tolist()
    run = {q['id']: [ids[i] for i in np.argsort(-s, kind='stable')[:10]] for q,s in zip(qs,scores)}
    qrels = {q['id']: dict.fromkeys(frame.loc[frame[q['attributes']].all(axis=1), 'id'], 1) for q in qs}
    vals = per_query_scores(run,qrels)
    families = sorted(set(q['family'] for q in qs))
    summary = {}
    for metric, values in vals.items():
        grouped = np.array([np.mean([v for v,q in zip(values,qs) if q['family']==family]) for family in families])
        lo, hi = bootstrap_ci(grouped)
        summary[metric] = {'mean':float(grouped.mean()),'ci_low':lo,'ci_high':hi,'families':len(families)}
    by_family = {family: float(np.mean([v for v,q in zip(vals['precision@10'],qs) if q['family']==family])) for family in families}
    return summary, by_family, run

def evaluate():
    # Validation alone selects family/mixing weight. Test metrics never select.
    with (OUT / 'model.pkl').open('rb') as f:
        bundle = pickle.load(f)
    prototypes = np.load(OUT / 'prototype_embeddings.npy')
    report, chosen = {}, None
    for split in ['validation', 'test']:
        frame, qs = load_split(split), read(split+'_queries.json')
        emb, qemb = np.load(OUT / f'{split}_embeddings.npy'), np.load(OUT / f'{split}_queries.npy')
        cosine = qemb @ emb.T
        weights = query_weights(qemb, prototypes)
        scores = {'bm25': bm25(frame.input_text, [q['text'] for q in qs]), 'pretrained_minilm': cosine}
        probs = {}
        for family in bundle['models']:
            probs[family] = probabilities(bundle, family, frame, emb)
            scores[family+'_supervised'] = weights @ probs[family].T
        if split == 'validation':
            options = []
            for family in bundle['models']:
                for alpha in [0, .5, 1]:
                    mixed = (1-alpha)*rank_percentiles(cosine)+alpha*rank_percentiles(scores[family+'_supervised'])
                    summary, _, _ = summarize(mixed,frame,qs)
                    options.append({'family':family,'alpha':alpha,'ndcg':summary['ndcg@10']['mean']})
            chosen = max(options,key=lambda o:o['ndcg'])
            save('selection.json', {'selected':chosen,'validation_grid':options})
        scores['selected_hybrid'] = (1-chosen['alpha'])*rank_percentiles(cosine)+chosen['alpha']*rank_percentiles(scores[chosen['family']+'_supervised'])
        outputs = {}
        for name,s in scores.items():
            summary, by_family, run = summarize(s,frame,qs)
            outputs[name] = {'metrics':summary,'precision_by_family':by_family}
            save(f'{split}_{name}_run.json',run)
        # Shuffle queries across semantic families while keeping evaluation labels.
        wrong = np.roll(weights, 3 if split=='test' else 2, axis=0) @ probs[chosen['family']].T
        outputs['wrong_query_supervised'] = {'metrics':summarize(wrong,frame,qs)[0]}
        baseline = {q['family']:float(frame[q['attributes']].all(axis=1).mean()) for q in qs}
        for comparison in ['pretrained_minilm', 'bm25']:
            differences = np.array([outputs['selected_hybrid']['precision_by_family'][a]-outputs[comparison]['precision_by_family'][a] for a in baseline])
            outputs['paired_p10_difference_vs_'+comparison] = {'mean':float(differences.mean()),'ci95':bootstrap_ci(differences)}
        outputs['random_expected_precision'] = {'mean':float(np.mean(list(baseline.values()))),'by_family':baseline}
        outputs['query_top1_intent_accuracy'] = float(np.mean([ATTRS[i] in q['attributes'] for i,q in zip(weights.argmax(axis=1),qs)]))
        outputs['query_intent_mapping'] = [{'query':q['text'], 'expected':q['attributes'][0],
            'predicted':ATTRS[int(w.argmax())], 'weight':float(w.max())} for q,w in zip(qs,weights)]
        from sklearn.metrics import average_precision_score, roc_auc_score
        outputs['attribute_prediction'] = {family: {
            a: {'average_precision':float(average_precision_score(frame[a].astype(int),p[:,j])),
                'roc_auc':float(roc_auc_score(frame[a].astype(int),p[:,j])),
                'listed_prevalence':float(frame[a].mean())}
            for j,a in enumerate(ATTRS)} for family,p in probs.items()}
        report[split] = outputs
        save('evaluation.json', report)
        print(split, json.dumps({n:o['metrics'].get('precision@10') for n,o in outputs.items() if isinstance(o,dict) and 'metrics' in o}), flush=True)
    save('examples.json', search_examples(bundle, chosen))

def search_examples(bundle, chosen):
    frame = load_split('test')
    qs = read('test_queries.json')
    run = read('test_selected_hybrid_run.json')
    lookup = frame.set_index('id')
    return [{'query':q['text'], 'results':[{'id':i,'name':str(lookup.loc[i,'name_clean']),
                'text':lookup.loc[i,'input_text'], 'url':str(lookup.loc[i,'listing_url']),
                'listed_attribute_matches':bool(lookup.loc[i,q['attributes']].all())} for i in run[q['id']][:3]]} for q in qs]

def search(query):
    # Search uses saved text features/predictions only; no held-out label access.
    with (OUT / 'model.pkl').open('rb') as f:
        bundle = pickle.load(f)
    chosen = read('selection.json')['selected']
    frame = load_split('test', columns=['id','name_clean','listing_url','input_text'])
    emb = np.load(OUT / 'test_embeddings.npy')
    model = encoder()
    qemb = model.encode([query],normalize_embeddings=True)
    p = probabilities(bundle,chosen['family'],frame,emb)
    supervised = query_weights(qemb,np.load(OUT/'prototype_embeddings.npy')) @ p.T
    scores = (1-chosen['alpha'])*rank_percentiles(qemb@emb.T)+chosen['alpha']*rank_percentiles(supervised)
    for i in np.argsort(-scores[0],kind='stable')[:10]:
        row = frame.iloc[i]
        print(json.dumps({'id':row.id,'name':row.name_clean,'url':row.listing_url,'text':row.input_text},ensure_ascii=False))

def diagnose():
    """Reuse the previous small synthetic document-negation set, without tuning."""
    from synthetic_contrasts import CONTRASTS
    with (OUT/'model.pkl').open('rb') as f:
        bundle = pickle.load(f)
    selected = read('selection.json')['selected']
    model = encoder()
    prototypes = np.load(OUT/'prototype_embeddings.npy')
    records = []
    for kind, (query,pairs) in CONTRASTS.items():
        texts = [s for pair in pairs for s in pair]
        emb = encode_texts(model,texts)
        q = model.encode([query],normalize_embeddings=True)
        base = (q@emb.T).reshape(-1,2)
        frame = pd.DataFrame({'input_text':texts})
        p = probabilities(bundle,selected['family'],frame,emb)
        learned = (query_weights(q,prototypes)@p.T).reshape(-1,2)
        for (positive,negative), b,s in zip(pairs,base,learned):
            mixed = (1-selected['alpha'])*rank_percentiles(b[None,:])+selected['alpha']*rank_percentiles(s[None,:])
            records.append({'kind':kind,'positive':positive,'negative':negative,
                            'pretrained_correct':bool(b[0]>b[1]),'supervised_correct':bool(s[0]>s[1]),
                            'hybrid_correct':bool(mixed[0,0]>mixed[0,1]),
                            'pretrained_scores':b.tolist(),'supervised_scores':s.tolist()})
    save('negation_diagnostic.json',{'note':'Previously seen, assistant-authored 20 pairs; not independent validation. Strict ties count as incorrect. Hybrid ranks within each pair.',
        'counts':{k:sum(r[k] for r in records) for k in ['pretrained_correct','supervised_correct','hybrid_correct']},'total':len(records),'records':records})
    print(read('negation_diagnostic.json')['counts'],flush=True)

if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['prepare','encode','train','evaluate','search','diagnose'])
    ap.add_argument('--query')
    args = ap.parse_args()
    if args.action == 'search':
        if not args.query:
            ap.error('--query is required')
        search(args.query)
    else:
        globals()[args.action]()
