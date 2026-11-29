"""Learn evidence-support ranking from explicit AI annotations.

Unknown = no demonstrated textual support, NOT a negative amenity fact.
Fixed logistic model, leave-one-query-family-out evaluation, host/listing/near
document exclusion in every fold. Same incomplete labelled pools for all methods.
"""
import argparse,json,pickle,re,hashlib,sys
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score,balanced_accuracy_score
from sklearn.feature_extraction.text import TfidfVectorizer
import processed_retrieval as v3
from airbnb.load import load_processed
from airbnb.evaluate import bootstrap_ci,ndcg_at_k

OUT=v3.OUT.parent/'ai_evidence_v5'
STRICT=v3.OUT.parent/'generalization_v4'
FEATURES=['query_document_cosine','max_query_sentence_cosine','top3_query_sentence_mean',
          'max_soft_intent_sentence_cosine','strict_attribute_prediction','log_word_count']

def save(name,obj):
    OUT.mkdir(exist_ok=True,parents=True)
    (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')

def read(name):return json.loads((OUT/name).read_text(encoding='utf-8'))

def sentences(text):
    # Evidence-agnostic fixed segments; gold quote never enters the feature path.
    words=re.split(r'(?<=[.!?])\s+|[\u2022\n]+',text)
    result=[]
    for part in words:
        tokens=part.split()
        for start in range(0,len(tokens),64):
            result.append(' '.join(tokens[start:start+80]))
            if start+80>=len(tokens):break
    return result or ['']

def features(encoder,texts,document_embeddings,query_embeddings,base_scores):
    passages=[];bounds=[]
    for t in texts:
        start=len(passages);passages.extend(sentences(t));bounds.append((start,len(passages)))
    se=encoder.encode(passages,batch_size=64,normalize_embeddings=True,show_progress_bar=False)
    proto=np.load(v3.OUT/'prototype_embeddings.npy')
    weights=v3.query_weights(query_embeddings,proto)
    soft=weights@proto
    soft/=np.maximum(np.linalg.norm(soft,axis=1,keepdims=True),1e-12)
    result=[]
    for i,(start,end) in enumerate(bounds):
        sims=se[start:end]@query_embeddings[i]
        result.append([float(document_embeddings[i]@query_embeddings[i]),float(sims.max()),
            float(np.sort(sims)[-3:].mean()),float((se[start:end]@soft[i]).max()),
            float(base_scores[i]),float(np.log1p(len(texts[i].split())))])
    return np.asarray(result)

def fit(x,y):
    model=make_pipeline(StandardScaler(),LogisticRegression(C=1,class_weight='balanced',max_iter=1000,random_state=6740))
    model.fit(x,y)
    assert model[-1].n_iter_.max()<1000
    return model

def summarize(scores,rows):
    families=sorted(set(r['family'] for r in rows));by={};ranks={}
    for family in families:
        inds=[i for i,r in enumerate(rows) if r['family']==family]
        order=sorted(inds,key=lambda i:(-float(scores[i]),rows[i]['pair_id']))
        top=order[:3];rel={i:1 for i in inds if rows[i]['judgment']=='Relevant'}
        by[family]={'support_at_3':sum(rows[i]['judgment']=='Relevant' for i in top)/3,
            'unknown_at_3':sum(rows[i]['judgment']=='Insufficient info' for i in top)/3,
            'contradiction_at_3':sum(rows[i]['judgment']=='Not relevant' for i in top)/3,
            'pool_size':len(inds),'supported_in_pool':len(rel),
            'ndcg_at_3':float(ndcg_at_k(order,rel,3)) if rel else None}
        ranks[family]=[rows[i]['pair_id'] for i in order]
    overall={}
    for metric in ['support_at_3','unknown_at_3','contradiction_at_3','ndcg_at_3']:
        vals=np.array([x[metric] for x in by.values() if x[metric] is not None])
        overall[metric]={'mean':float(vals.mean()),'ci95':bootstrap_ci(vals),'families':len(vals)}
    return {'overall':overall,'by_family':by,'ranks':ranks}

def main():
    rows=read('annotations.json')
    qs=json.loads((v3.OUT/'test_queries.json').read_text())
    lookup={q['text']:(i,q['family']) for i,q in enumerate(qs)}
    for r in rows:r['family']=lookup[r['query']][1]
    # Freeze before evaluation. Family-out avoids training on alternate wordings
    # of a held-out intent. Host and near-text exclusions guard repeated listings.
    save('protocol.json',{'annotation_origin':'AI_assistant, no human review','n_pairs':len(rows),
        'target':'Does supplied text demonstrate relevance? Unknown remains unknown amenity truth.',
        'features':FEATURES,'fixed_model':'StandardScaler + logistic C=1 balanced classes',
        'evaluation':'12 leave-one-query-family-out folds; purge shared historical hosts and text cosine >=0.80',
        'candidate_pool':'unchanged 105 pooled examples; not all 5010 documents, no full-corpus recall',
        'primary_metric':'supported evidence fraction at 3; this is not amenity-presence accuracy',
        'ndcg':'exclude families without any supported candidate, report their count',
        'selection':'No tuning or selection based on these fold scores',
        'annotation_sha256':hashlib.sha256((OUT/'annotations.json').read_bytes()).hexdigest()})
    doc=v3.load_split('test');index={i:j for j,i in enumerate(doc.id)}
    de=np.load(v3.OUT/'test_embeddings.npy')
    qe=np.load(v3.OUT/'test_queries.npy')
    qemb=np.array([qe[lookup[r['query']][0]] for r in rows])
    demb=np.array([de[index[r['listing_id']]] for r in rows])
    with (STRICT/'strict_dense_model.pkl').open('rb') as f:strict=pickle.load(f)['models']
    predicted=np.column_stack([m.predict_proba(demb)[:,1] for m in strict])
    baseline=(v3.query_weights(qemb,np.load(v3.OUT/'prototype_embeddings.npy'))*predicted).sum(axis=1)
    encoder=v3.encoder()
    x=features(encoder,[r['provided_text'] for r in rows],demb,qemb,baseline)
    y=np.array([r['judgment']=='Relevant' for r in rows],dtype=int)
    np.save(OUT/'features.npy',x)
    # Split metadata are never model features.
    source=load_processed('listings');source['id']=source.id.astype(str)
    hosts={i:set(g.host_id.dropna().astype(str)) for i,g in source[source.id.isin([r['listing_id'] for r in rows])].groupby('id')}
    text=[' '.join(re.findall(r'[a-z]+',r['provided_text'].lower())) for r in rows]
    t=TfidfVectorizer(ngram_range=(3,3),use_idf=False,dtype=np.float32).fit_transform(text)
    sim=(t@t.T).toarray();long=np.array([len(s.split())>=25 for s in text]);sim*=long[:,None]&long[None,:]
    oof=np.full(len(rows),np.nan);folds=[]
    for family in sorted(set(r['family'] for r in rows)):
        test=np.array([r['family']==family for r in rows]);test_ids={r['listing_id'] for r,m in zip(rows,test) if m}
        test_hosts=set().union(*(hosts[i] for i in test_ids))
        train=np.array([not test[i] and r['listing_id'] not in test_ids and not hosts[r['listing_id']]&test_hosts and not (sim[i,test]>=.8).any() for i,r in enumerate(rows)])
        assert len(set(y[train]))==2
        assert not set(r['listing_id'] for r,m in zip(rows,train) if m)&test_ids
        model=fit(x[train],y[train]);oof[test]=model.predict_proba(x[test])[:,1]
        folds.append({'family':family,'train_pairs':int(train.sum()),'test_pairs':int(test.sum()),
                      'train_pair_ids':[r['pair_id'] for r,m in zip(rows,train) if m],
                      'test_pair_ids':[r['pair_id'] for r,m in zip(rows,test) if m]})
    assert np.isfinite(oof).all()
    cosine=np.sum(demb*qemb,axis=1)
    # Simple fixed semantic evidence heuristic is an essential ablation.
    methods={'strict_attribute_model':baseline,'pretrained_document_cosine':cosine,
             'untrained_sentence_cosine':x[:,1],'learned_evidence_oof':oof}
    result={name:summarize(scores,rows) for name,scores in methods.items()}
    for comparison in ['strict_attribute_model','untrained_sentence_cosine']:
        d=np.array([result['learned_evidence_oof']['by_family'][k]['support_at_3']-result[comparison]['by_family'][k]['support_at_3'] for k in result['learned_evidence_oof']['by_family']])
        result['paired_vs_'+comparison]={'difference':float(d.mean()),'ci95':bootstrap_ci(d)}
    result['support_classification_oof']={'balanced_accuracy_at_0_5':float(balanced_accuracy_score(y,oof>=.5)),
                                         'roc_auc':float(roc_auc_score(y,oof))}
    save('evaluation.json',result);save('folds.json',folds)
    save('oof_predictions.json',[{'pair_id':r['pair_id'],'family':r['family'],'judgment':r['judgment'],
        **{name:float(s[i]) for name,s in methods.items()}} for i,r in enumerate(rows)])
    # This all-label model is for subsequent use, never the source of OOF scores.
    final=fit(x,y)
    with (OUT/'evidence_reranker.pkl').open('wb') as f:pickle.dump({'model':final,'features':FEATURES,'annotation_origin':'AI_assistant','n_training_pairs':len(rows)},f)
    save('feature_weights.json',dict(zip(FEATURES,final[-1].coef_[0].tolist())))
    print(json.dumps({k:v['overall'] for k,v in result.items() if isinstance(v,dict) and 'overall' in v},indent=2))

def search(query):
    encoder=v3.encoder();q=encoder.encode([query],normalize_embeddings=True)
    docs=v3.load_split('test',columns=['id','input_text','name_clean','listing_url'])
    emb=np.load(v3.OUT/'test_embeddings.npy')
    with (STRICT/'strict_dense_model.pkl').open('rb') as f:heads=pickle.load(f)['models']
    predicted=np.column_stack([m.predict_proba(emb)[:,1] for m in heads])
    baseline=(v3.query_weights(q,np.load(v3.OUT/'prototype_embeddings.npy'))@predicted.T)[0]
    # First-stage retrieval union protects against the attribute query mapper's errors.
    candidates=np.array(sorted(set(np.argsort(-baseline)[:30])|set(np.argsort(-(emb@q[0]))[:30])))
    sub=docs.iloc[candidates]
    x=features(encoder,sub.input_text.tolist(),emb[candidates],np.repeat(q,len(candidates),axis=0),baseline[candidates])
    with (OUT/'evidence_reranker.pkl').open('rb') as f:model=pickle.load(f)['model']
    scores=model.predict_proba(x)[:,1]
    for j in np.argsort(-scores)[:10]:
        row=sub.iloc[j]
        print(json.dumps({'id':row.id,'title':row.name_clean,'text':row.input_text,'url':row.listing_url,
                          'evidence_score':round(float(scores[j]),4),'note':'AI-trained evidence score; not a verified amenity fact'},ensure_ascii=False))

if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['train','search']);ap.add_argument('--query');a=ap.parse_args()
    if a.action=='train':main()
    else:
        if not a.query:ap.error('--query required')
        search(a.query)
