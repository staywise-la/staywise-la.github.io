"""Create blind pilot records and a blank 40-query collection plan.

The exported records contain no amenity labels, model names, ranks or scores.
Pilot questions are old assistant-authored examples; human queries are blank.
"""
import json,random,hashlib
from pathlib import Path
import pandas as pd
from processed_retrieval import ROOT,OUT as V3

V4=V3.parent/'generalization_v4'

def main():
    rng=random.Random(6740)
    docs=pd.read_parquet(V3/'test.parquet').set_index('id')
    queries=json.loads((V3/'test_queries.json').read_text())
    selected=queries[::3]
    files={'bm25':V3/'test_bm25_run.json','pretrained':V3/'test_pretrained_minilm_run.json',
           'original_dense':V3/'test_dense_supervised_run.json','strict_dense':V4/'test_strict_dense_run.json'}
    runs={k:json.loads(p.read_text()) for k,p in files.items()}
    rows=[]; coordinator=[]
    for q in selected:
        candidates=set()
        for run in runs.values():candidates.update(run[q['id']][:2])
        available=[i for i in docs.index if i not in candidates]
        candidates.update(rng.sample(available,2))
        ids=sorted(candidates);rng.shuffle(ids)
        for lid in ids:
            pair='P'+hashlib.sha256((q['id']+':'+lid).encode()).hexdigest()[:10]
            row=docs.loc[lid]
            rows.append({'pair_id':pair,'query':q['text'],'provided_text':row.input_text,
                'judgment':'','evidence_quote':'','reason':'','annotator_id':'','listing_id':lid,
                'source_url':str(row.listing_url)})
            coordinator.append({'pair_id':pair,'query_id':q['id'],'listing_id':lid,
                'systems':{name:(r[q['id']].index(lid)+1 if lid in r[q['id']] else None) for name,r in runs.items()}})
    rng.shuffle(rows)
    kinds=['single_requirement']*12+['multiple_requirements']*12+['negation_or_exclusion']*8+['subjective_need']*8
    human=[]
    for i,kind in enumerate(kinds):
        human.append({'query_id':f'H{i+1:03}','suggested_type':kind,'author_id':'','english_query':'',
            'must_have':'','nice_to_have':'','must_not_have':'','clarification_needed':'','approved_query':''})
    payload={'human_queries':human,'pilot':rows,'pilot_query_count':len(selected),'pilot_pair_count':len(rows),
        'source_snapshot':'2026-09-14','pilot_status':'Existing assistant-authored queries; unlabelled pilot, not independent human test.',
        'source_folder':'https://drive.google.com/drive/folders/11kCegfO6J0hLFW2_dVHMGyhdR_JyPI3b'}
    target=V4/'annotation_input'
    target.mkdir(exist_ok=True,parents=True)
    (target/'annotation_data.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    (V4/'pilot_coordinator_key.json').write_text(json.dumps(coordinator,indent=2),encoding='utf-8')
    (V4/'annotation_protocol.json').write_text(json.dumps({'seed':6740,'pilot_questions':12,'pilot_pairs':len(rows),
        'pilot_sampling':'deduplicated top 2 each of four systems plus 2 random candidates per query, shuffled',
        'blinding':'No model IDs, scores, ranks or amenity truth in annotator workbook',
        'judgments':'Relevant / Not relevant / Insufficient info',
        'human_query_slots':40,'annotations_completed':0,'reviewer_process':'Two independent private copies, reconcile after both submit',
        'future_queries':'Write before viewing results; freeze families and reserve a separate final test before training',
        'limits':'Pilot pool is incomplete; no full-corpus recall estimate; not yet human evaluation'},indent=2),encoding='utf-8')
    print(len(rows),'blind pilot pairs; 40 blank human query slots; zero judgments filled.')

if __name__=='__main__':main()
