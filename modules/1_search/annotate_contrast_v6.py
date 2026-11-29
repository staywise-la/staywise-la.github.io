"""Explicit AI reading judgments, fixed before training. No regex auto-labels."""
import json,hashlib
from collections import Counter
from prepare_contrast_v6 import OUT,QUERIES
import processed_retrieval as v3

# S=supported; C=contradicted; U=unknown. Quotes are verbatim, reasons are Chinese.

def main():
 LABELS=json.loads((OUT/"label_decisions.json").read_text(encoding="utf8"))
 rows=json.loads((OUT/'blind_candidates.json').read_text(encoding='utf8'))+json.loads((OUT/'supplement_candidates.json').read_text(encoding='utf8'))
 assert set(LABELS)=={r['pair_id'] for r in rows}
 for r in rows:
  code,quote,reason=LABELS[r['pair_id']]
  assert not quote or quote in r['provided_text'],r['pair_id']
  assert code=='U' or quote
  r.update(label={'S':'supported','C':'contradicted','U':'unknown'}[code],evidence_quote=quote,reason=reason,annotator_id='AI_assistant',origin='real_listing_ai_annotation')
 for split in ['train','validation','test']:
  selected=[r for r in rows if r['split']==split]
  path=OUT/f'{split}_real_annotations.json'
  path.write_text(json.dumps(selected,ensure_ascii=False,indent=2),encoding='utf8')
  print(split,len(selected),dict(Counter(r['label'] for r in selected)))
 (OUT/'annotation_manifest.json').write_text(json.dumps({'annotator':'AI_assistant; no human review','counts':dict(Counter(r['label'] for r in rows)),
 'hashes':{s:hashlib.sha256((OUT/f'{s}_real_annotations.json').read_bytes()).hexdigest() for s in ['train','validation','test']},
 'interpretations':['Full/fully-appointed kitchen is treated as supporting an ordinary cooking stove; bare kitchen/kitchenette is unknown.','Free parking supplied with lodging is assumed usable during the stay absent restrictions; not verified parking regulations.','Dog weight restriction without query weight is unknown.','Hot plate despite explicit no stove is contradicted for the literal stove request; human review recommended.'],
 'independence':'Held-out new listings/hosts and query wording, not held-out intent categories; same AI annotator across splits.'},ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':main()
