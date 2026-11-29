"""Experimental retrieval demo. Defaults to validation-selected method."""
import argparse,json,pickle
import numpy as np
import torch
import processed_retrieval as v3
import ai_evidence_reranker as v5
from train_contrast_v6 import OUT,BASE,LABELS,PairClassifier,predict,read,embedding_features,AutoTokenizer

def search(query,method='selected'):
 torch.set_num_threads(4)
 if method=='selected':method=read('validation_selected_method.json')['method']
 encoder=v3.encoder();q=encoder.encode([query],normalize_embeddings=True)
 docs=v3.load_split('test',columns=['id','input_text','name_clean','listing_url']);emb=np.load(v3.OUT/'test_embeddings.npy')
 with (v5.STRICT/'strict_dense_model.pkl').open('rb') as f:heads=pickle.load(f)['models']
 attr=np.column_stack([m.predict_proba(emb)[:,1] for m in heads])
 first=(v3.query_weights(q,np.load(v3.OUT/'prototype_embeddings.npy'))@attr.T)[0]
 candidates=sorted(set(np.argsort(-first)[:30])|set(np.argsort(-(emb@q[0]))[:30]))
 sub=docs.iloc[candidates]
 rows=[{'query':query,'provided_text':r.input_text} for r in sub.itertuples()]
 probs=None
 if method=='cross_encoder':
  model=PairClassifier();model.load_state_dict(torch.load(OUT/'cross_encoder.pt',weights_only=True,map_location='cpu'))
  tokenizer=AutoTokenizer.from_pretrained(str(BASE),local_files_only=True)
  probs=predict(model,tokenizer,rows);scores=probs[:,0]
 else:
  x=embedding_features(encoder,rows)
  if method in ['sentence_cosine','document_cosine']:scores=x[:,1 if method=='sentence_cosine' else 0]
  elif method=='augmented_logistic':
   with (OUT/'augmented_logistic.pkl').open('rb') as f:model=pickle.load(f)
   probs=model.predict_proba(x);scores=probs[:,0]
  else:
   with (v5.OUT/'evidence_reranker.pkl').open('rb') as f:model=pickle.load(f)['model']
   scores=model.predict_proba(x)[:,1]
 for i in np.argsort(-scores)[:10]:
  row=sub.iloc[i]
  result={'method':method,'listing_id':row.id,'title':row.name_clean,'url':row.listing_url,'score':float(scores[i]),'text':row.input_text,
   'note':'Experimental AI-trained score, not verified amenity facts. Search corpus: 5010 listings.'}
  if probs is not None:result['class_scores']=dict(zip(LABELS,probs[i].astype(float)))
  print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
 import sys
 sys.stdout.reconfigure(encoding='utf8')
 ap=argparse.ArgumentParser();ap.add_argument('--query',required=True);ap.add_argument('--method',default='selected',choices=['selected','cross_encoder','augmented_logistic','sentence_cosine','document_cosine','v5_evidence_model']);a=ap.parse_args()
 search(a.query,a.method)
