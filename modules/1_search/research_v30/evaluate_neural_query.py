"""Open the reserved query test once, after an experiment freezes a candidate."""
import argparse,json
import numpy as np
import torch
from transformers import AutoTokenizer
from scoped_v19 import S,read,write,digest
from integrated_search.engine import IntegratedSearch,DEFAULT_BASE
from parser_v21 import predict
from neural_query_v25 import QueryModel,states,targets,parsed
from train_v25 import old_states

def main():
    p=argparse.ArgumentParser();p.add_argument('experiment',choices=['neural_query_v25','neural_query_v27']);args=p.parse_args();out=S/args.experiment
    assert not (out/'test_evaluation.json').exists();frozen=read(out/'frozen.json');assert all(digest(out/n)==h for n,h in frozen['files'].items())
    selection=read(out/'selection.json');assert selection['method']=='neural','No changed candidate; leave test unopened.'
    engine=IntegratedSearch(progress=lambda s:print(s,flush=True));rows=read(out/'test.json');texts=[r['query'] for r in rows];base=old_states(predict(engine.models['query'],engine.encoder,texts));gold=targets(rows)
    model=QueryModel(DEFAULT_BASE,selection['layers']);model.load_state_dict(torch.load(out/'query.pt',map_location='cpu',weights_only=True));tok=AutoTokenizer.from_pretrained(str(DEFAULT_BASE),local_files_only=True)
    neural=states(model,tok,texts);mixed=np.where(np.array(selection['mask'])[None,:],neural,base);bc=np.all(base==gold,axis=1);nc=np.all(mixed==gold,axis=1)
    bmiss=int(((gold[:,3]==1)&(base[:,3]==0)).sum());nmiss=int(((gold[:,3]==1)&(mixed[:,3]==0)).sum())
    result=dict(total=len(rows),baseline_exact=int(bc.sum()),candidate_exact=int(nc.sum()),baseline_missed_unsupported=bmiss,candidate_missed_unsupported=nmiss,
      improved=int((~bc&nc).sum()),regressed=int((bc&~nc).sum()),deployable=bool(nc.sum()>bc.sum() and nmiss<=bmiss),
      rows=[dict(query=r,baseline=b,candidate=n,baseline_exact=bool(be),candidate_exact=bool(ne)) for r,b,n,be,ne in zip(rows,parsed(base),parsed(mixed),bc,nc)],
      note='New AI-authored query test; not full-corpus or end-to-end accuracy. Architecture/checkpoints selected before opening this test. No query rewording or retraining using these answers.')
    write(out/'test_evaluation.json',result);print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
