"""Train a real cross-encoder locally; choose epoch on validation, test once."""
import os,json,pickle,random,hashlib,copy
from pathlib import Path
import numpy as np
import torch
from torch import nn
from transformers import AutoModel,AutoTokenizer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score,confusion_matrix
import processed_retrieval as v3
import ai_evidence_reranker as v5
from prepare_contrast_v6 import OUT,QUERIES
from airbnb.evaluate import ndcg_at_k

LABELS=['supported','contradicted','unknown']
BASE=Path(os.environ['DATA_DIR'])/'models/minilm-local'
SEED=6746

def read(name):return json.loads((OUT/name).read_text(encoding='utf8'))
def save(name,value):(OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')

def build_train():
 old=v5.read('annotations.json');train=[]
 for r in old:
  train.append(dict(pair_id='v5-'+r['pair_id'],query=r['query'],provided_text=r['provided_text'],listing_id=r['listing_id'],
    label={'Relevant':'supported','Not relevant':'contradicted','Insufficient info':'unknown'}[r['judgment']],origin='real_listing_ai_annotation',source_group=r['listing_id']))
 for r in read('train_real_annotations.json'):
  for j,q in enumerate(QUERIES[r['topic']]['train']):
   train.append(dict(r,pair_id=r['pair_id']+f'-q{j}',query=q,source_group=r['listing_id']))
 # Authored contrasts are training-only, fictional, and never presented as listings.
 phrases={
 'pets':[
 ['Guests may bring their dogs into this rental.','Dogs are not allowed in this rental.','The host has a dog, but guest pet rules are not stated.'],
 ['Pets are welcome; a refundable pet deposit applies.','We do not accept pets, even with a deposit.','A dog park is nearby. Please ask about the pet policy.'],
 ['Your dog can stay with you inside the apartment.','Your dog cannot stay inside the apartment.','The owner takes her dog away during bookings.'],
 ['No smoking indoors. Dogs are welcome to stay.','No smoking indoors. Dogs are prohibited.','No smoking indoors. There are dog-friendly cafes nearby.']],
 'parking':[
 ['Free overnight parking is included for one car.','Overnight parking costs $25 per car.','Parking is available, but the cost is not specified.'],
 ['The garage charges a fee, but free overnight street parking is also available.','The only overnight parking option is the paid garage.','There is a garage nearby; its overnight rules and fees are unspecified.'],
 ['Leave your car here all night at no extra cost.','Leave your car here all night for an additional fee.','The listing mentions a carport without saying if it is free overnight.'],
 ['One overnight space is free; additional parking passes cost $10.','Every overnight space requires a $10 parking pass.','Free coffee is provided. There is street parking with unspecified restrictions.']],
 'kitchen':[
 ['A working stove is available for guests to cook dinner.','There is no stove; only a microwave is available.','The kitchenette has a fridge; other cooking equipment is not described.'],
 ['Use the shared kitchen stove to boil pasta or fry eggs.','Guests may not use the kitchen stove.','A kitchen is mentioned but access and appliances are not specified.'],
 ['The apartment includes a fully equipped kitchen and gas range.','The apartment has no kitchen or cooking facilities.','Restaurants and cooking classes are nearby.'],
 ['No smoking is permitted. Cooking on the stove is allowed.','No smoking is permitted. Cooking on the stove is not allowed.','No smoking is permitted. A breakfast preparation area is mentioned.']]}
 contexts=['A bright guest suite near a bus stop. ','A compact holiday apartment with a private entrance. ','A comfortable home for a short visit. ','A city rental with a bedroom and a sitting area. ']
 for topic,triples in phrases.items():
  for i,triple in enumerate(triples):
   for label,text in zip(LABELS,triple):
    group=f'synthetic-{topic}-{i}-{label}'
    for j,q in enumerate(QUERIES[topic]['train'][:3]):
     train.append(dict(pair_id=group+f'-q{j}',query=q,provided_text=contexts[i]+text,label=label,origin='synthetic_authored_training_only',source_group=group))
 assert len(train)==341
 save('training_pairs.json',train)
 return train

def expanded(split):
 result=[]
 for r in read(f'{split}_real_annotations.json'):
  for j,q in enumerate(QUERIES[r['topic']][split]):
   result.append(dict(r,pair_id=r['pair_id']+f'-q{j}',query=q,query_id=r['topic']+f'-q{j}',source_group=r['listing_id']))
 return result

class PairClassifier(nn.Module):
 def __init__(self):
  super().__init__();self.encoder=AutoModel.from_pretrained(str(BASE),local_files_only=True)
  self.head=nn.Sequential(nn.Dropout(.1),nn.Linear(self.encoder.config.hidden_size,3))
  for p in self.encoder.parameters():p.requires_grad=False
  for layer in self.encoder.encoder.layer[-2:]:
   for p in layer.parameters():p.requires_grad=True
 def forward(self,batch):
  hidden=self.encoder(**batch).last_hidden_state;mask=batch['attention_mask'].unsqueeze(-1)
  return self.head((hidden*mask).sum(1)/mask.sum(1).clamp(min=1))

def tokens(tokenizer,rows):
 return tokenizer([r['query'] for r in rows],[r['provided_text'] for r in rows],padding=True,truncation='only_second',max_length=384,return_tensors='pt')

def predict(model,tokenizer,rows):
 model.eval();parts=[]
 with torch.no_grad():
  for start in range(0,len(rows),8):parts.append(torch.softmax(model(tokens(tokenizer,rows[start:start+8])),dim=1).numpy())
 return np.concatenate(parts)

def evaluate(rows,scores,probabilities=None):
 by={}
 for query_id in sorted({r['query_id'] for r in rows}):
  ix=[i for i,r in enumerate(rows) if r['query_id']==query_id];order=sorted(ix,key=lambda i:(-float(scores[i]),rows[i]['pair_id']))
  top=order[:3];rel={i:1 for i in ix if rows[i]['label']=='supported'}
  by[query_id]={'support_at_3':sum(rows[i]['label']=='supported' for i in top)/3,
    'contradiction_at_3':sum(rows[i]['label']=='contradicted' for i in top)/3,
    'unknown_at_3':sum(rows[i]['label']=='unknown' for i in top)/3,
    'ndcg_at_3':float(ndcg_at_k(order,rel,3)) if rel else None,
    'top3':[rows[i]['pair_id'] for i in top],'pool_size':len(ix)}
 result={'overall':{k:float(np.mean([v[k] for v in by.values() if v[k] is not None])) for k in ['support_at_3','contradiction_at_3','unknown_at_3','ndcg_at_3']},'by_query':by}
 if probabilities is not None:
  y=[LABELS.index(r['label']) for r in rows];pred=probabilities.argmax(1)
  result['macro_f1']=float(f1_score(y,pred,labels=[0,1,2],average='macro',zero_division=0))
  result['confusion_matrix_true_rows_predicted_cols']=confusion_matrix(y,pred,labels=[0,1,2]).tolist()
 return result

def embedding_features(encoder,rows):
 texts=[r['provided_text'] for r in rows];queries=[r['query'] for r in rows]
 # Cache duplicate documents/queries across training paraphrases.
 unique=list(dict.fromkeys(texts));d=v3.encode_texts(encoder,unique);index={s:i for i,s in enumerate(unique)}
 de=np.array([d[index[s]] for s in texts]);q=encoder.encode(queries,normalize_embeddings=True,show_progress_bar=False)
 with (v5.STRICT/'strict_dense_model.pkl').open('rb') as f:heads=pickle.load(f)['models']
 probs=np.column_stack([m.predict_proba(de)[:,1] for m in heads])
 base=(v3.query_weights(q,np.load(v3.OUT/'prototype_embeddings.npy'))*probs).sum(1)
 return v5.features(encoder,texts,de,q,base)

def baseline_results(rows,x,augmented):
 with (v5.OUT/'evidence_reranker.pkl').open('rb') as f:old=pickle.load(f)['model']
 ap=augmented.predict_proba(x)
 scores={'v5_evidence_model':old.predict_proba(x)[:,1],'document_cosine':x[:,0],'sentence_cosine':x[:,1],'augmented_logistic':ap[:,0]}
 return {name:evaluate(rows,s,ap if name=='augmented_logistic' else None) for name,s in scores.items()},scores

def main():
 if (OUT/'test_evaluation.json').exists():raise RuntimeError('Test already evaluated; no silent repeated tuning')
 random.seed(SEED);np.random.seed(SEED);torch.manual_seed(SEED);torch.set_num_threads(4)
 train=build_train();val=expanded('validation')
 save('training_config.json',{'seed':SEED,'epochs':4,'batch_size':8,'max_tokens':384,'encoder_lr':2e-5,'head_lr':3e-4,
  'trainable':'last 2 of 6 MiniLM transformer layers + new 3-class head; paired query and description self-attention',
  'epoch_selection':'validation support@3, then macro F1; ties choose earlier epoch',
  'train_counts':{o:sum(r['origin']==o for r in train) for o in set(r['origin'] for r in train)},
  'test_status':'not read by training loop; evaluate once after checkpoint selection',
  'recommendation_selection':'validation support@3, then lower contradiction@3; ties prefer v5, sentence, document, logistic, cross',
  'data_hashes':read('annotation_manifest.json')['hashes']})
 tokenizer=AutoTokenizer.from_pretrained(str(BASE),local_files_only=True)
 lengths=tokenizer([r['query'] for r in train],[r['provided_text'] for r in train],truncation=False)['input_ids']
 save('truncation_audit.json',{'training_pairs':len(train),'training_pairs_over_384':sum(len(s)>384 for s in lengths),'max_training_tokens':max(map(len,lengths))})
 model=PairClassifier()
 opt=torch.optim.AdamW([{'params':[p for p in model.encoder.parameters() if p.requires_grad],'lr':2e-5},{'params':model.head.parameters(),'lr':3e-4}],weight_decay=.01)
 y=np.array([LABELS.index(r['label']) for r in train]);counts=np.bincount(y,minlength=3)
 lossfn=nn.CrossEntropyLoss(weight=torch.tensor(len(y)/(3*counts),dtype=torch.float32))
 best=None;history=[]
 for epoch in range(1,5):
  model.train();order=np.random.permutation(len(train));losses=[]
  for start in range(0,len(order),8):
   ix=order[start:start+8];batch=[train[i] for i in ix];opt.zero_grad()
   loss=lossfn(model(tokens(tokenizer,batch)),torch.tensor(y[ix],dtype=torch.long))
   loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.0);opt.step();losses.append(float(loss.detach()))
  probs=predict(model,tokenizer,val);evaluation=evaluate(val,probs[:,0],probs)
  key=(evaluation['overall']['support_at_3'],evaluation['macro_f1'])
  history.append({'epoch':epoch,'mean_train_loss':float(np.mean(losses)),'validation':evaluation})
  if best is None or key>best:
   best=key;torch.save(model.state_dict(),OUT/'cross_encoder.pt');save('selected_checkpoint.json',{'epoch':epoch,'validation':evaluation})
  save('training_history.json',history)
  print(json.dumps(history[-1]),flush=True)
 encoder=v3.encoder();xt=embedding_features(encoder,train);xv=embedding_features(encoder,val)
 augmented=make_pipeline(StandardScaler(),LogisticRegression(C=1,class_weight='balanced',max_iter=1000,random_state=SEED))
 augmented.fit(xt,y)
 with (OUT/'augmented_logistic.pkl').open('wb') as f:pickle.dump(augmented,f)
 val_results,_=baseline_results(val,xv,augmented);val_results['cross_encoder']=read('selected_checkpoint.json')['validation']
 preference=['v5_evidence_model','sentence_cosine','document_cosine','augmented_logistic','cross_encoder']
 chosen=max(preference,key=lambda k:(val_results[k]['overall']['support_at_3'],-val_results[k]['overall']['contradiction_at_3']))
 save('validation_evaluation.json',val_results);save('validation_selected_method.json',{'method':chosen,'before_test':True})
 # The new test is first loaded for scoring only after all model choices are saved.
 test=expanded('test');xx=embedding_features(encoder,test)
 results,scores=baseline_results(test,xx,augmented)
 model.load_state_dict(torch.load(OUT/'cross_encoder.pt',map_location='cpu',weights_only=True))
 probs=predict(model,tokenizer,test);scores['cross_encoder']=probs[:,0];results['cross_encoder']=evaluate(test,probs[:,0],probs)
 save('test_evaluation.json',results)
 save('test_predictions.json',[dict(pair_id=r['pair_id'],query=r['query'],listing_id=r['listing_id'],label=r['label'],
   scores={k:float(s[i]) for k,s in scores.items()},cross_class_probabilities=dict(zip(LABELS,probs[i].astype(float)))) for i,r in enumerate(test)])
 audit=read('truncation_audit.json')
 for split,rows in [('validation',val),('test',test)]:
  lens=tokenizer([r['query'] for r in rows],[r['provided_text'] for r in rows],truncation=False)['input_ids']
  audit[split+'_pairs_over_384']=sum(len(s)>384 for s in lens)
 save('truncation_audit.json',audit)
 print('FINAL',json.dumps({k:v['overall'] for k,v in results.items()}),flush=True)

if __name__=='__main__':main()
