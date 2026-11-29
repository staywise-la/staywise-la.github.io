"""Fixed-candidate stress test of v3, not a new untouched final test.

Purge training overlap with validation/test by any historical host ID,
observed operator strings, and normalized word-trigram cosine >= .80.
Compare the frozen v3 dense-head design with size-matched random controls.
No test labels affect purging, hyperparameters or model choice.
"""
import json, re, pickle, argparse
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits
import processed_retrieval as v3
from airbnb.load import load_processed
from airbnb.evaluate import bootstrap_ci

OLD=v3.OUT
OUT=OLD.parent/'generalization_v4'
# Observed operator-like strings in unlabelled titles. Not a complete registry.
BRANDS=['blueground','stayinla','viceroy santa monica','stile dtla',
        'stay awhile villas','oraklus','just bring your toothbrush','luxjb',
        'avantstay','villoura','alora reserve']
THRESHOLD=.80

def save(name,obj):
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')

def brands(text):
    s=re.sub(r'\s+',' ',text.lower())
    return {b for b in BRANDS if re.search(r'(?<!\w)'+re.escape(b)+r'(?!\w)',s)}

def normalized_words(text):
    return ' '.join(re.findall(r'[a-z]+',text.lower()))

def nearest(x,y,batch=256):
    """Exact sparse cosine maxima, with equal-weight word-trigram counts."""
    best=np.zeros(x.shape[0]); index=np.full(x.shape[0],-1,dtype=int)
    for start in range(0,x.shape[0],batch):
        scores=(x[start:start+batch]@y.T).toarray()
        index[start:start+len(scores)]=scores.argmax(axis=1)
        best[start:start+len(scores)]=scores.max(axis=1)
    return best,index

def fit_heads(x,frame):
    models=[]
    with threadpool_limits(limits=4):
        for a in v3.ATTRS:
            y=frame[a].to_numpy(dtype=int)
            assert len(set(y))==2,a
            m=LogisticRegression(C=1,max_iter=400,random_state=6740)
            m.fit(x,y)
            assert m.n_iter_.max()<400,a
            models.append(m)
    return models

def predict(models,x):
    return np.column_stack([m.predict_proba(x)[:,1] for m in models])

def main():
    frames={s:v3.load_split(s) for s in ['train','validation','test']}
    vectors={s:np.load(OLD/f'{s}_embeddings.npy') for s in frames}
    source=load_processed('listings')
    source['id']=source.id.astype(str)
    hostmap=source.dropna(subset=['host_id']).groupby('id').host_id.agg(lambda x:set(x.astype(str)))
    brandmap=source.assign(brands=source.text.fillna('').map(brands)).groupby('id').brands.agg(lambda xs:set().union(*xs))
    hosts={s:[set(hostmap.get(i,[])) for i in f.id] for s,f in frames.items()}
    bs={s:[set(brandmap.get(i,[])) for i in f.id] for s,f in frames.items()}
    hostsets={s:set().union(*xs) for s,xs in hosts.items()}
    brandsets={s:set().union(*xs) for s,xs in bs.items()}
    alltext=[normalized_words(t) for f in frames.values() for t in f.input_text]
    vec=TfidfVectorizer(ngram_range=(3,3),use_idf=False,norm='l2',dtype=np.float32)
    matrix=vec.fit_transform(alltext)
    ntrain,nval,ntest=[len(frames[s]) for s in frames]
    # Short texts do not have enough evidence for near-duplicate grouping.
    long=np.array([len(t.split())>=25 for t in alltext])
    matrix=matrix.multiply(long[:,None]).tocsr()
    sim,idx=nearest(matrix[:ntrain],matrix[ntrain:])
    vsim,vidx=nearest(matrix[ntrain:ntrain+nval],matrix[ntrain+nval:])
    protected_hosts=hostsets['validation']|hostsets['test']
    protected_brands=brandsets['validation']|brandsets['test']
    shared_host=np.array([bool(h&protected_hosts) for h in hosts['train']])
    shared_brand=np.array([bool(b&protected_brands) for b in bs['train']])
    near=sim>=THRESHOLD
    keep=~(shared_host|shared_brand|near)
    valkeep=~np.array([bool(h&hostsets['test']) or bool(b&brandsets['test']) or s>=THRESHOLD
                      for h,b,s in zip(hosts['validation'],bs['validation'],vsim)])
    assert keep.sum()>1000 and valkeep.sum()>100
    assert not set().union(*(hosts['train'][i] for i in np.where(keep)[0]))&protected_hosts
    assert not set().union(*(bs['train'][i] for i in np.where(keep)[0]))&protected_brands
    assert not (sim[keep]>=THRESHOLD).any()
    test_to_train_host=[bool(h&hostsets['train']) for h in hosts['test']]
    test_to_train_brand=[bool(b&brandsets['train']) for b in bs['test']]
    audit={'original_sizes':{s:len(f) for s,f in frames.items()},'strict_train_size':int(keep.sum()),
        'strict_validation_size':int(valkeep.sum()),'test_size_unchanged':ntest,
        'train_flags_overlapping':{'shared_host':int(shared_host.sum()),'shared_brand':int(shared_brand.sum()),'near_text':int(near.sum())},
        'old_test_shared_training_host':sum(test_to_train_host),'old_test_shared_training_brand':sum(test_to_train_brand),
        'operator_strings':{b:{s:sum(b in x for x in bs[s]) for s in bs} for b in BRANDS},
        'missing_host_by_split':{s:sum(not h for h in hs) for s,hs in hosts.items()},
        'near_duplicate_definition':'cosine >= 0.80 of L2-normalized word-trigram counts, lowercase alphabetic tokens, minimum 25 words; no IDF',
        'near_threshold':THRESHOLD,'brand_coverage':'11 observed operator-like strings, not exhaustive',
        'test_status':'previously inspected v3 36 queries; stress-test evidence, not a fresh independent holdout',
        'training_targets':'listed amenities (False is unlisted)',
        'purge_uses_labels':False,'design':'retain exact v3 test candidate pool; retrain fixed dense heads C=1 alpha=1; three size-matched random controls'}
    save('audit.json',audit)
    frames['train'].assign(shared_host=shared_host,shared_brand=shared_brand,near_text=near,max_similarity=sim,kept=keep)[['id','snapshot_date','shared_host','shared_brand','near_text','max_similarity','kept']].to_parquet(OUT/'training_audit.parquet',index=False)
    np.save(OUT/'train_keep.npy',keep);np.save(OUT/'validation_keep.npy',valkeep)
    pool=pd.concat([frames['validation'],frames['test']],ignore_index=True)
    examples=[]
    for i in np.argsort(-sim)[:15]:
        r=pool.iloc[idx[i]]
        examples.append({'similarity':float(sim[i]),'train_id':frames['train'].iloc[i].id,'other_id':r.id,
                         'training_text':frames['train'].iloc[i].input_text,'heldout_text':r.input_text})
    save('near_duplicate_examples.json',examples)
    print('AUDIT',json.dumps(audit),flush=True)
    models=fit_heads(vectors['train'][keep],frames['train'].loc[keep])
    with (OUT/'strict_dense_model.pkl').open('wb') as f:
        pickle.dump({'models':models,'attributes':v3.ATTRS,'C':1},f)
    with (OLD/'model.pkl').open('rb') as f: original=pickle.load(f)['models']['dense']
    models_by_name={'original_dense':original,'strict_dense':models}
    for seed in [6740,6741,6742]:
        inds=np.random.default_rng(seed).choice(ntrain,size=int(keep.sum()),replace=False)
        models_by_name['size_control_'+str(seed)]=fit_heads(vectors['train'][inds],frames['train'].iloc[inds])
        print('Trained size control',seed,flush=True)
    results={}
    for split,mask in [('validation',valkeep),('test',np.ones(ntest,dtype=bool))]:
        frame=frames[split].loc[mask].reset_index(drop=True); emb=vectors[split][mask]
        qs=json.loads((OLD/f'{split}_queries.json').read_text())
        qemb=np.load(OLD/f'{split}_queries.npy');proto=np.load(OLD/'prototype_embeddings.npy')
        weights=v3.query_weights(qemb,proto)
        scores={'bm25':v3.bm25(frame.input_text,[q['text'] for q in qs]),'pretrained_minilm':qemb@emb.T}
        for name,ms in models_by_name.items():scores[name]=weights@predict(ms,emb).T
        results[split]={}
        for name,s in scores.items():
            summary,by_family,run=v3.summarize(s,frame,qs)
            results[split][name]={'metrics':summary,'precision_by_family':by_family}
            save(f'{split}_{name}_run.json',run)
        results[split]['random_expected_p10']=float(np.mean([frame[q['attributes']].all(axis=1).mean() for q in qs]))
        for comparison in ['original_dense','pretrained_minilm']:
            a=results[split]['strict_dense']['precision_by_family'];b=results[split][comparison]['precision_by_family']
            diff=np.array([a[k]-b[k] for k in a])
            results[split]['paired_vs_'+comparison]={'mean':float(diff.mean()),'ci95':bootstrap_ci(diff)}
        a=results[split]['strict_dense']['precision_by_family']
        diff=np.array([a[k]-np.mean([results[split]['size_control_'+str(seed)]['precision_by_family'][k] for seed in [6740,6741,6742]]) for k in a])
        results[split]['paired_vs_mean_size_controls']={'mean':float(diff.mean()),'ci95':bootstrap_ci(diff)}
        save('evaluation.json',results)
        print(split,{n:x['metrics']['precision@10']['mean'] for n,x in results[split].items() if isinstance(x,dict) and 'metrics' in x},flush=True)
    save('protocol.json',{'query_file_sha256':__import__('hashlib').sha256((OLD/'test_queries.json').read_bytes()).hexdigest(),
                          'fixed_classifier':'dense logistic C=1','model_selection':'none; fixed previous validation choice',
                          'human_annotation':'pending, not fabricated'})

if __name__=='__main__':
    main()
