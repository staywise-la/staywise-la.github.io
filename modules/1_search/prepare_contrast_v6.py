"""Freeze text-only challenge pools before AI annotation or model selection."""
import json, re, hashlib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
import processed_retrieval as v3
from airbnb.load import load_processed

OUT=v3.OUT.parent/'contrast_v6'
QUERIES={
 'pets':{'train':['I am bringing my dog; pets must be allowed.','Can my dog stay here with me?','Please find somewhere that welcomes a guest with a dog.','My dog is travelling with me, so I need a dog-friendly rental.'],
 'validation':['I need accommodation that permits my pet dog to stay.'],
 'test':['My four-legged travel buddy needs to be allowed inside our accommodation.','We cannot leave our dog behind; can he come and stay with us?']},
 'parking':{'train':['I need free overnight parking for my car.','I want to park overnight without paying a parking fee.','Can I leave my car overnight at no extra charge?','Find a stay with parking that is free overnight.'],
 'validation':['My car needs a free place to park for the night.'],
 'test':['The rental car will be with us all night, and paying to park is a deal-breaker.','I need somewhere to leave the car until morning without adding anything to the bill.']},
 'kitchen':{'train':['I need a kitchen with a stove to cook dinner.','I want to cook meals on a stove during my stay.','Find a place where I can use a stove to make dinner.','A stove for cooking my own meals is essential.'],
 'validation':['I need access to a stove so I can cook my meals.'],
 'test':['We plan to boil pasta and fry eggs ourselves, so we need a stove we can use.','Takeout is not our plan: we need a usable stovetop to prepare hot meals.']}}
PATTERNS={
 'pets':[r'no pets|pets? (?:are )?not allowed|no dogs|pet.free|no animals',r'pet.friendly|dog.friendly|pets? (?:are )?(?:welcome|allowed)|dogs? (?:are )?(?:welcome|allowed)',r'\bdog\b|\bcat\b|\bpets?\b'],
 'parking':[r'paid parking|parking.{0,35}(?:\$|fee|paid|charge)|no parking|parking.{0,20}not (?:included|available)',r'free.{0,25}parking|parking.{0,25}free',r'parking|garage|driveway'],
 'kitchen':[r'no (?:full )?kitchen|no stove|no cooking|kitchen.{0,20}(?:not available|not included)|without.{0,10}(?:kitchen|stove)',r'full(?:y equipped)? kitchen|stove|cooktop|stovetop',r'kitchenette|microwave|kitchen']}

def main():
 OUT.mkdir(parents=True,exist_ok=True)
 if (OUT/'blind_candidates.json').exists():raise RuntimeError('Frozen pool already exists')
 previous=json.loads((v3.OUT.parent/'ai_evidence_v5/annotations.json').read_text(encoding='utf8'))
 source=load_processed('listings');source['id']=source.id.astype(str)
 hosts=source.dropna(subset=['host_id']).groupby('id').host_id.agg(lambda s:set(s.astype(str))).to_dict()
 oldids={r['listing_id'] for r in previous};blocked=set().union(*(hosts.get(i,set()) for i in oldids))
 chosen=[];used=set(oldids)
 # Existing strict keep masks exclude held-out hosts/near copies from original train.
 for split in ['test','validation','train']:
  frame=v3.load_split(split)
  if split!='test':frame=frame[np.load(v3.OUT.parent/'generalization_v4'/f'{split}_keep.npy')]
  frame=frame.sample(frac=1,random_state=6746)
  for topic,patterns in PATTERNS.items():
   counts=[3,3,2,2] if split!='validation' else [1,1,1,1]
   for bucket,(pattern,n) in enumerate(zip(patterns+[None],counts)):
    candidates=frame if pattern is None else frame[frame.input_text.str.contains(pattern,case=False,regex=True)]
    accepted=0
    for row in candidates.itertuples():
     if row.id in used or hosts.get(row.id,set())&blocked:continue
     if len(row.input_text.split())<12:continue
     chosen.append(dict(pair_id=f'{split}-{topic}-{sum(r["split"]==split and r["topic"]==topic for r in chosen):02}',
       split=split,topic=topic,listing_id=row.id,provided_text=row.input_text,source_url=row.listing_url,
       query=QUERIES[topic][split][0],selection_bucket=bucket,hosts=sorted(hosts.get(row.id,set()))))
     used.add(row.id);blocked.update(hosts.get(row.id,set()));accepted+=1
     if accepted==n:break
    if accepted<n:raise RuntimeError((split,topic,bucket,accepted,n))
 # Fail closed for near text across splits and old AI labels.
 texts=[r['provided_text'] for r in chosen]+[r['provided_text'] for r in previous]
 x=TfidfVectorizer(ngram_range=(3,3),use_idf=False).fit_transform(texts);sim=(x@x.T).toarray()
 conflicts=[]
 for i,r in enumerate(chosen):
  for j in range(i+1,len(texts)):
   if j<len(chosen) and chosen[j]['split']==r['split']:continue
   if sim[i,j]>=.8:conflicts.append([i,j,float(sim[i,j])])
 if conflicts:raise RuntimeError(conflicts)
 (OUT/'blind_candidates.json').write_text(json.dumps(chosen,ensure_ascii=False,indent=2),encoding='utf8')
 (OUT/'queries.json').write_text(json.dumps(QUERIES,indent=2),encoding='utf8')
 (OUT/'protocol.json').write_text(json.dumps({'seed':6746,'annotation':'AI pending; quote required for supported/contradicted',
 'sampling':'keyword-enriched challenge pools, not representative search results; bucket is NOT a label',
 'features':'query + supplied name/description; no amenities/reasons/quotes',
 'split':'source v3 train/validation/test; strict v4 keep masks; disjoint historical hosts, IDs and cross-split trigram cosine<0.8; exclude all v5 annotation hosts',
 'training':'real AI annotations plus explicitly synthetic contrasts; paraphrases stay in split',
 'candidate_models':'frozen MiniLM + logistic reranker baseline; trainable pairwise MiniLM classifier; fixed 4 epochs, choose epoch using validation support@3 then macro F1',
 'test':'two new phrasings per topic, three topics; inspect scores once after validation selection; no later tuning',
 'labels':['supported','contradicted','unknown'],'pool_sha256':hashlib.sha256((OUT/'blind_candidates.json').read_bytes()).hexdigest()},indent=2),encoding='utf8')
 print('Frozen',len(chosen),'real candidates')

if __name__=='__main__':main()
