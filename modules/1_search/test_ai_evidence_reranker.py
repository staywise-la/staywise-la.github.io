import pytest
import numpy as np
from ai_evidence_reranker import summarize, sentences, read

def test_unknown_is_separate_and_empty_relevance_has_no_ndcg():
    rows=[dict(pair_id=str(i),family='parking',judgment=j) for i,j in enumerate(['Insufficient info','Not relevant','Insufficient info'])]
    # Add a positive family so the overall nDCG aggregation has a defined value.
    rows += [dict(pair_id=str(i+3),family='pets',judgment='Relevant') for i in range(3)]
    result=summarize(np.arange(6),rows)['by_family']['parking']
    assert result['ndcg_at_3'] is None
    assert result['unknown_at_3']==2/3
    assert result['contradiction_at_3']==1/3
    assert result['support_at_3']==0

def test_passages_preserve_negation_and_long_text_tail():
    text='No kitchen. '+ ' '.join(['word']*200)+ ' finaltoken'
    parts=sentences(text)
    assert parts[0]=='No kitchen.'
    assert parts[-1].endswith('finaltoken')

def test_saved_annotations_and_fold_isolation():
    from ai_evidence_reranker import OUT
    if not (OUT/"annotations.json").exists() or not (OUT/"folds.json").exists():
        pytest.skip("Optional historical artifacts are not installed")
    rows=read('annotations.json'); lookup={r['pair_id']:r for r in rows}
    assert len(rows)==len(lookup)==105
    for row in rows:
        assert row['annotator_id']=='AI_assistant'
        if row['judgment']!='Insufficient info':
            assert row['evidence_quote'] and row['evidence_quote'] in row['provided_text']
    folds=read('folds.json'); seen=[]
    for fold in folds:
        train=[lookup[i] for i in fold['train_pair_ids']]
        test=[lookup[i] for i in fold['test_pair_ids']]
        assert not {r['listing_id'] for r in train}&{r['listing_id'] for r in test}
        assert not {r['query'] for r in train}&{r['query'] for r in test}
        seen.extend(fold['test_pair_ids'])
    assert len(seen)==len(set(seen))==105
