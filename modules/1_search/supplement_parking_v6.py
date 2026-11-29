"""Pre-training sampling amendment: tighten parking contrast keyword pool."""
import json,hashlib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
import processed_retrieval as v3
from prepare_contrast_v6 import OUT,QUERIES
from airbnb.load import load_processed

def main():
    if (OUT/"supplement_candidates.json").exists():
        raise RuntimeError("Frozen supplementary pool already exists")
    rows=json.loads((OUT/'blind_candidates.json').read_text(encoding='utf8'))
    old=json.loads((v3.OUT.parent/'ai_evidence_v5/annotations.json').read_text(encoding='utf8'))
    source=load_processed('listings');source['id']=source.id.astype(str)
    hosts=source.dropna(subset=['host_id']).groupby('id').host_id.agg(lambda s:set(s.astype(str))).to_dict()
    ids={r['listing_id'] for r in rows+old};blocked=set().union(*(hosts.get(i,set()) for i in ids))
    added=[]
    for split,n in [('test',4),('validation',2),('train',2)]:
     frame=v3.load_split(split)
     if split!='test':frame=frame[np.load(v3.OUT.parent/'generalization_v4'/f'{split}_keep.npy')]
     frame=frame[frame.input_text.str.contains(r'no parking|paid parking|parking (?:is |for |costs |available for )?\$|parking fee',case=False,regex=True)].sample(frac=1,random_state=6747)
     for r in frame.itertuples():
      if r.id in ids or hosts.get(r.id,set())&blocked:continue
      added.append(dict(pair_id=f'{split}-parking-extra{sum(a["split"]==split for a in added)}',split=split,topic='parking',listing_id=r.id,provided_text=r.input_text,source_url=r.listing_url,query=QUERIES['parking'][split][0],hosts=sorted(hosts.get(r.id,set())),selection_bucket='tight_parking_keyword'))
      ids.add(r.id);blocked.update(hosts.get(r.id,set()))
      if sum(a['split']==split for a in added)==n:break
     assert sum(a['split']==split for a in added)==n
    combined=rows+added
    x=TfidfVectorizer(ngram_range=(3,3),use_idf=False).fit_transform([r['provided_text'] for r in combined+old]);sim=(x@x.T).toarray()
    for i,r in enumerate(combined):
     for j in range(i+1,len(combined+old)):
      if j<len(combined) and combined[j]['split']==r['split']:continue
      assert sim[i,j]<.8,(i,j)
    (OUT/'supplement_candidates.json').write_text(json.dumps(added,ensure_ascii=False,indent=2),encoding='utf8')
    (OUT/'sampling_amendment.json').write_text(json.dumps({'reason':'Initial broad parking regex also matched additional fees and unrelated charges; add tight-keyword candidates BEFORE labels/training. Buckets still are not answers.','n_added':len(added),'sha256':hashlib.sha256((OUT/'supplement_candidates.json').read_bytes()).hexdigest()},indent=2),encoding='utf8')
    for r in added:print(r['pair_id']+' | '+r['provided_text']+'\n')

if __name__=="__main__":
    main()
