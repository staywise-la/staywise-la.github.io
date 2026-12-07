"""Build a portable local bundle; retain physical listings until after hard filtering."""
import json,pickle,hashlib
from pathlib import Path
import numpy as np,pandas as pd
from search_v21 import Search21
from scoped_v19 import S,digest,write

def clean(value):
    if value is None or pd.isna(value):return None
    if hasattr(value,'item'):return value.item()
    if hasattr(value,'isoformat'):return value.isoformat()
    return value

def main():
    out=S/'serving_integrated_v22';assert not (out/'manifest.json').exists(),'Bundle already exported; preserve version'
    out.mkdir(exist_ok=True);engine=Search21();docs={}
    for t,a in engine.documents19.items():
        if a['kind']=='new':docs[t]=a
        else:
            old=engine.doc14['topics'][t]
            if old['kind']!='baseline':docs[t]=dict(kind='v14',artifact=old)
            else:
                assert t!='pets','Unsupported legacy pet fallback'
                docs[t]=dict(kind='lexical_context',document=engine.model['document'][t],context=engine.model['context'][t],context_weight=engine.selection['topics'][t]['context_weight'])
    with (out/'models.pkl').open('wb') as f:pickle.dump(dict(query=engine.parser21,documents=docs,gates=engine.new_gates),f)
    with np.load(S/'serving_cross_encoder_v7_full/retrieval.npz',allow_pickle=False) as z:np.savez(out/'retrieval.npz',**{k:z[k] for k in z.files},centroids=engine.baseline['centroids'])
    fields={'name':'name_clean','neighbourhood':'neighbourhood_cleansed','region':'neighbourhood_group_cleansed','room_type':'room_type','accommodates':'accommodates','bedrooms':'bedrooms','price':'price_num','min_nights':'minimum_nights','max_nights':'maximum_nights','rating':'review_scores_rating','n_reviews':'number_of_reviews','picture_url':'picture_url','listing_url':'listing_url','latitude':'latitude','longitude':'longitude','price_quote_nights':'price_quote_nights','price_quote_checkin_date':'price_quote_checkin_date','price_quote_checkout_date':'price_quote_checkout_date','price_outlier':'price_outlier'}
    columns=list(set(['id','text','desc_is_generic','is_bookable_next_year']+list(fields.values())))
    paths=sorted((S.parent/'listings').glob('snapshot_date=*'));latest=paths[-1];frame=pd.read_parquet(latest,columns=columns);frame['id']=frame.id.astype(str)
    original=len(frame);frame=frame[frame.is_bookable_next_year.fillna(False)].copy();frame['input_text']=frame.text.fillna('');generic=frame.desc_is_generic.fillna(False);frame.loc[generic,'input_text']=frame.loc[generic,'name_clean'].fillna('')
    frame=frame[frame.input_text.str.strip().ne('')].drop_duplicates('id')
    groups=json.loads((S/'full_catalog_v8/duplicate_groups.json').read_text(encoding='utf-8'));records={}
    for r in frame.to_dict('records'):
        records[r['id']]=dict(id=r['id'],text=r['input_text'],is_bookable_next_year=True,**{k:clean(r.get(c)) for k,c in fields.items()})
    index=[]
    for row in engine.catalog:
        assert records[row['id']]['text']==row['text'],'Indexed source changed; rebuild index explicitly'
        members=groups[row['id']];assert all(i in records for i in members)
        index.append(dict(canonical_id=row['id'],members=members))
    assert set(records)=={i for g in index for i in g['members']},'Unindexed eligible listings'
    write(out/'catalog.json',dict(snapshot=latest.name.split('=',1)[1],snapshot_rows=original,eligible_rows=len(records),indexed_groups=len(index),records=records,groups=index))
    # Frozen legacy output samples verify the faster document path independently of export.
    ids=np.array([0,1,7,15,31,78,155,303,501,999,2000,5000]);p,_=engine.score_documents(ids)
    write(out/'reference.json',dict(documents=[dict(id=engine.catalog[i]['id'],scores=p[j].tolist()) for j,i in enumerate(ids)],queries=[dict(query=q,parsed=engine.interpret(q,engine.encode(q))) for q in ['I need to bring my dog and use a stove.','A cooking hob is required; free overnight parking would be nice.','I need a pool and a stove.']]))
    base=json.loads((S/'serving_cross_encoder_v7_full/manifest.json').read_text(encoding='utf-8'))['base_model_sha256']
    manifest=dict(version='integrated-v22',query_model='v21',document_model='v19 (kitchen retained baseline)',snapshot=latest.name.split('=',1)[1],files={n:digest(out/n) for n in ['models.pkl','retrieval.npz','catalog.json','reference.json']},base_model_sha256=base,hard_filter_order='Physical latest-snapshot bookable/nonempty listings -> hard filters -> one member per duplicate-description group -> full eligible index retrieval -> learned evidence gates',topics=['pets','parking','kitchen'],data_notice='Historical quotes, not live rates or date-specific availability. Price quotes may use different stay lengths. No amenities are indexed or used as oracle amenity filters.')
    write(out/'manifest.json',manifest);print(json.dumps({k:v for k,v in manifest.items() if k not in ['files','base_model_sha256']},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
