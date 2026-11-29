import pytest
import hashlib,json
import numpy as np
from prepare_contrast_v6 import OUT
from train_contrast_v6 import read,build_train,evaluate
import processed_retrieval as v3

def test_annotation_integrity_and_isolation():
    if not (OUT/"annotation_manifest.json").exists():
        pytest.skip("Optional historical artifacts are not installed")
    splits={s:read(f'{s}_real_annotations.json') for s in ['train','validation','test']}
    manifest=read('annotation_manifest.json')
    for s,rows in splits.items():
        assert hashlib.sha256((OUT/f'{s}_real_annotations.json').read_bytes()).hexdigest()==manifest['hashes'][s]
        for r in rows:
            assert r['label'] in ['supported','contradicted','unknown']
            assert not r['evidence_quote'] or r['evidence_quote'] in r['provided_text']
            assert r['annotator_id']=='AI_assistant'
        for t,other in splits.items():
            if s==t:continue
            assert not {r['listing_id'] for r in rows}&{r['listing_id'] for r in other}
            assert not {h for r in rows for h in r['hosts']}&{h for r in other for h in r['hosts']}
    old=json.loads((v3.OUT.parent/'ai_evidence_v5/annotations.json').read_text(encoding='utf8'))
    assert not {r['listing_id'] for r in old}&{r['listing_id'] for r in splits['test']}

def test_synthetic_data_is_training_only_and_paraphrases_stay_together():
    if not (OUT/"training_pairs.json").exists():
        pytest.skip("Optional historical artifacts are not installed")
    train=read('training_pairs.json')
    assert len(train)==341
    assert sum(r['origin']=='synthetic_authored_training_only' for r in train)==108
    heldout=read('validation_real_annotations.json')+read('test_real_annotations.json')
    assert all(r['origin']=='real_listing_ai_annotation' for r in heldout)
    assert not {r.get('listing_id') for r in train}&{r['listing_id'] for r in heldout}
    assert not {r['query'] for r in train}&{r['query'] for r in heldout}

def test_ranking_separates_contradictions_and_unknowns():
    rows=[dict(pair_id=str(i),query_id='q',label=l) for i,l in enumerate(['supported','unknown','contradicted','supported'])]
    result=evaluate(rows,np.array([.9,.8,.7,.6]))['overall']
    assert result['support_at_3']==1/3
    assert result['unknown_at_3']==1/3
    assert result['contradiction_at_3']==1/3
