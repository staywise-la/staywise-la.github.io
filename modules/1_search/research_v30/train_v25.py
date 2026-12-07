"""CPU neural adaptation with a frozen-encoder control and validation-only blending."""
import itertools,random,time,json,gc
import numpy as np
import torch
from transformers import AutoTokenizer
from prepare_v25 import OUT
from scoped_v19 import read,write,digest
from integrated_search.engine import IntegratedSearch,DEFAULT_BASE
from parser_v21 import predict
from neural_query_v25 import QueryModel,targets,tokenize,states

def old_states(pred):
    topics=['pets','parking','kitchen']
    return np.array([[2 if t in r['requirements'] else 1 if t in r['preferences'] else 0 for t in topics]+[int(r['unsupported'])] for r in pred],dtype=np.int64)

def select(neural,baseline,gold,epoch):
    baseline_exact=np.all(baseline==gold,axis=1);result=[]
    for mask in itertools.product([False,True],repeat=4):
        mixed=np.where(np.array(mask)[None,:],neural,baseline);exact=np.all(mixed==gold,axis=1)
        if exact[:80].sum()<baseline_exact[:80].sum() or exact.sum()<baseline_exact.sum():continue
        guard=int(((mixed[:,3]==1)&(gold[:,3]==1)).sum())
        result.append(((int(exact.sum()),guard,-sum(mask),-epoch),dict(mask=list(mask),exact=int(exact.sum()),old80=int(exact[:80].sum()),extra6=int(exact[80:].sum()),unsupported_detected=guard)))
    return max(result,key=lambda r:r[0])

def main():
    assert not (OUT/'frozen.json').exists()
    assert not (OUT/'training_started.json').exists(),'Resume explicitly from recorded checkpoint, do not overwrite a run.'
    p=read(OUT/'protocol.json');assert all(digest(OUT/n)==h for n,h in p['hashes'].items());cfg=p['options'];torch.set_num_threads(4)
    engine=IntegratedSearch(progress=lambda s:print(s,flush=True));train=read(OUT/'train.json');val=read(OUT/'validation.json');texts=[r['query'] for r in train];vt=[r['query'] for r in val]
    baseline=old_states(predict(engine.models['query'],engine.encoder,vt));gold=targets(val);y=targets(train)
    write(OUT/'training_started.json',dict(train_count=len(train),validation_count=len(val),options=cfg,baseline_exact=int(np.all(baseline==gold,axis=1).sum()),time=time.time()))
    del engine;gc.collect()
    tok=AutoTokenizer.from_pretrained(str(DEFAULT_BASE),local_files_only=True)
    assert max(len(tok.encode(t)) for t in texts+vt)<=128
    losses=[torch.nn.CrossEntropyLoss(weight=torch.tensor(len(y)/(n*np.bincount(y[:,i],minlength=n)),dtype=torch.float32)) for i,n in enumerate([3,3,3,2])]
    bestkey,best=select(baseline,baseline,gold,0);best.update(method='baseline',epoch=0);audit=[]
    for layers in cfg['train_layers']:
        random.seed(cfg['seed']);np.random.seed(cfg['seed']);torch.manual_seed(cfg['seed']);model=QueryModel(DEFAULT_BASE,layers)
        params=[{'params':model.heads.parameters(),'lr':cfg['head_lr']}]
        if layers:params.append({'params':[p for p in model.encoder.parameters() if p.requires_grad],'lr':cfg['encoder_lr']})
        opt=torch.optim.AdamW(params,weight_decay=.01)
        cached=None
        if not layers:
            model.eval();chunks=[]
            with torch.inference_mode():
                for start in range(0,len(texts),32):
                    batch=tokenize(tok,texts[start:start+32]);h=model.encoder(**batch).last_hidden_state;m=batch['attention_mask'].unsqueeze(-1);chunks.append(((h*m).sum(1)/m.sum(1).clamp(min=1)).clone())
            cached=torch.cat(chunks).clone();print('Frozen control embeddings cached',flush=True)
        for epoch in range(1,cfg['epochs']+1):
            model.train();order=np.random.permutation(len(texts));values=[];starttime=time.perf_counter()
            for step,start in enumerate(range(0,len(order),cfg['batch_size']),1):
                ix=order[start:start+cfg['batch_size']];opt.zero_grad()
                if cached is None:pred=model(tokenize(tok,[texts[i] for i in ix]))
                else:pred=[head(model.dropout(cached[ix])) for head in model.heads]
                loss=sum(fn(pred[i],torch.tensor(y[ix,i])) for i,fn in enumerate(losses))/4
                loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1);opt.step();values.append(float(loss.detach()))
                if step%40==0:print('PROGRESS',layers,epoch,step,'loss',round(float(np.mean(values)),4),flush=True)
            pred=states(model,tok,vt);key,selected=select(pred,baseline,gold,epoch)
            result=dict(layers=layers,epoch=epoch,loss=float(np.mean(values)),seconds=round(time.perf_counter()-starttime,2),neural_exact=int(np.all(pred==gold,axis=1).sum()),selected=selected)
            audit.append(result);write(OUT/'training_audit.json',audit)
            if key>bestkey:
                bestkey=key;best=dict(selected,method='neural',layers=layers,epoch=epoch);torch.save(model.state_dict(),OUT/'query.pt');write(OUT/'selection_progress.json',best)
            torch.save(dict(model=model.state_dict(),optimizer=opt.state_dict(),layers=layers,epoch=epoch,torch_rng=torch.get_rng_state(),numpy_rng=np.random.get_state()),OUT/'resume.pt')
            print('EPOCH',json.dumps(result),flush=True)
        del model,opt,cached;gc.collect()
    write(OUT/'selection.json',best)
    names=['selection.json','protocol.json','train.json','validation.json','test.json','training_audit.json']+(['query.pt'] if best['method']=='neural' else [])
    write(OUT/'frozen.json',dict(files={n:digest(OUT/n) for n in names},test_opened=False));print('FROZEN',best,flush=True)

if __name__=='__main__':main()
