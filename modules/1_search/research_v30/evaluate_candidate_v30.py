"""Reserved tests of validation-selected v27 query and v29 parking candidates."""
import json,pickle
import numpy as np
from scoped_v19 import S,read,write,digest,TOPICS,LABELS
from integrated_search.engine import IntegratedSearch
from parser_v21 import predict
from neural_query_v25 import targets
from train_v25 import old_states
from train_v26 import counts
from nli_probe_v28 import NLI,DOC
OUT=S/'candidate_v30'

def main():
    assert not (OUT/'evaluation.json').exists();sel=read(OUT/'selection.json')
    assert all(digest(S/n/'frozen.json')==h for n,h in sel['source_freezes'].items())
    assert sel['query']['method']=='neural_query_v27'
    assert sel['documents']['parking']['method']=='nli_calibrated_v29'
    assert sel['documents']['kitchen']['method']=='baseline'
    assert digest(S/'neural_query_v25/test.json')==sel['query_test_sha256'];assert digest(S/'pair_evidence_v26/test_labels.json')==sel['document_test_labels_sha256']
    write(OUT/'acceptance_protocol.json',dict(query='Strictly improve fresh exact count without increasing missed unsupported requirements.',documents='Strictly reduce false acceptances, retain >=90% baseline supported, no more explicit contradictions. Ties do not justify replacing a component.',future='After using these findings to tune, reserve new tests.'))
    engine=IntegratedSearch(progress=lambda s:print(s,flush=True))
    # The query experiment evaluator checks frozen hashes before one-shot scoring.
    from evaluate_neural_query import main as query_main
    import sys
    path=S/'neural_query_v27/test_evaluation.json'
    if not path.exists():
        del engine
        sys.argv=['evaluate_neural_query.py','neural_query_v27'];query_main()
        engine=IntegratedSearch(progress=lambda s:print(s,flush=True))
    q=read(path);query=dict(q,accept=q['deployable']);print('QUERY', {k:v for k,v in query.items() if k!='rows'},flush=True)
    labels=read(S/'pair_evidence_v26/test_labels.json');assert digest(S/'pair_evidence_v26/test_labels.json')==read(S/'pair_evidence_v26/label_lock.json')['sha256'];nli=NLI()
    with (S/'nli_calibrated_v29/documents.pkl').open('rb') as f:models=pickle.load(f)
    docs={}
    for t in ['parking','kitchen']:
        rr=[r for r in labels if r['topic']==t];texts=[r['provided_text'] for r in rr];bp=engine.score_texts(texts)[:,TOPICS.index(t)];g=engine.models['gates'][t];bk=(bp[:,0]>=g['support_threshold'])&(bp[:,1]<=g['contradiction_threshold'])
        if t=='parking':
            a=models[t];scores=nli.score(texts,[DOC[t]]*len(texts));m=a['model'];p=m.predict_proba(np.column_stack([scores,bp]));p=p[:,[list(m.classes_).index(l) for l in LABELS]];keep=(p[:,0]>=a['support_threshold'])&(p[:,1]<=a['contradiction_threshold'])
            if a['mode']=='veto':keep &= bk
        else:p=bp;keep=bk
        bm=counts(bk,rr);nm=counts(keep,rr);accept=nm['unknown']+nm['contradicted']<bm['unknown']+bm['contradicted'] and nm['supported']>=.9*bm['supported'] and nm['contradicted']<=bm['contradicted']
        docs[t]=dict(total=len(rr),baseline=bm,candidate=nm,accept=bool(accept),rows=[dict(listing_id=r['listing_id'],label=r['label'],baseline_accept=bool(b),candidate_accept=bool(n),baseline_scores=x.tolist(),candidate_scores=y.tolist()) for r,b,n,x,y in zip(rr,bk,keep,bp,p)]);print('DOCUMENT',t,bm,nm,accept,flush=True)
    write(OUT/'evaluation.json',dict(query=query,documents=docs,note='Small AI-authored query and targeted-source tests. Not whole-corpus or end-to-end accuracy. Only validation selected the tested candidates.'))

if __name__=='__main__':main()
