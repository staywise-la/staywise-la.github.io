"""Hard filters first, full eligible learned retrieval, then learned evidence gates."""
import hashlib,json,pickle,sqlite3,time,threading
import re
from pathlib import Path
import numpy as np
from scipy.special import expit,softmax
from parser_v21 import predict as parse_ml
from scoped_v19 import document_probabilities,selected_spans,LABELS,TOPICS
from .filters import parse as parse_hard,merge,matches,select_groups,generic_request

ROOT=Path(__file__).resolve().parents[3]
DEFAULT_BUNDLE=ROOT/'data/processed/search/serving_integrated_v22'
DEFAULT_BASE=ROOT/'data/models/minilm-local'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))

def contexts(text):
    import re
    starts=[0]+[m.end() for m in re.finditer(r'(?<=[.!?;])\s+|\n+',text)];out=[]
    for j,start in enumerate(starts):
        end=starts[min(j+2,len(starts)-1)] if j+2<len(starts) else len(text);part=text[start:end].strip()
        if part:out.append(part)
    return list(dict.fromkeys(out)) or [text]

def ordered(model,texts):
    p=model.predict_proba(texts);return p[:,[list(model.classes_).index(l) for l in LABELS]]

def candidate_indices(emb,probs,proto,qe,count=100):
    learned=probs@softmax(qe@proto.T/.05);dense=emb@qe
    return np.array(sorted(set(np.argsort(-learned)[:count])|set(np.argsort(-dense)[:count])),dtype=int)

class IntegratedSearch:
    def __init__(self,bundle=DEFAULT_BUNDLE,base=DEFAULT_BASE,progress=None):
        from threadpoolctl import threadpool_limits
        threadpool_limits(limits=2)
        import torch
        from sentence_transformers import SentenceTransformer
        torch.set_num_threads(4);self.lock=threading.RLock();self.bundle=Path(bundle);self.manifest=read(self.bundle/'manifest.json');self.progress=progress or (lambda _:None)
        self.progress('檢查模型與資料完整性…')
        for name,h in self.manifest['files'].items():
            if Path(name).name!=name or sha(self.bundle/name)!=h:raise ValueError('模型／資料檔案校驗失敗：'+name)
        for name,h in self.manifest['base_model_sha256'].items():
            if Path(name).name!=name or sha(Path(base)/name)!=h:raise ValueError('MiniLM 模型校驗失敗：'+name)
        with (self.bundle/'models.pkl').open('rb') as f:self.models=pickle.load(f)
        self.data=read(self.bundle/'catalog.json');self.records=self.data['records'];self.groups=self.data['groups'];self.areas=sorted({r['neighbourhood'] for r in self.records.values() if r['neighbourhood']})
        with np.load(self.bundle/'retrieval.npz',allow_pickle=False) as z:
            self.emb=z['embeddings'];self.proto=z['prototypes'];self.probs=expit(self.emb@z['coef'].T+z['intercept']);self.centroids=z['centroids']
        assert self.emb.shape==(len(self.groups),384) and np.isfinite(self.emb).all()
        assert set(self.records)=={i for g in self.groups for i in g['members']}
        self.progress('載入本機語意模型…');self.encoder=SentenceTransformer(str(base),local_files_only=True);self.encoder.max_seq_length=128
        self.neural_query=None
        if self.manifest.get('query_adapter')=='neural_v27':
            from neural_query_v25 import QueryModel
            self.query_config=read(self.bundle/'query_config.json')
            self.neural_query=QueryModel(base,self.query_config['layers'])
            self.neural_query.load_state_dict(torch.load(self.bundle/'query.pt',map_location='cpu',weights_only=True));self.neural_query.eval()
        # Only public listing scores are cached, never user queries. Cache version tracks weights.
        key=self.manifest['files']['models.pkl'][:16];self.cache=sqlite3.connect(self.bundle/f'scores-{key}-v1.sqlite',check_same_thread=False)
        self.cache.execute('CREATE TABLE IF NOT EXISTS scores (source_hash TEXT PRIMARY KEY, values_blob BLOB NOT NULL)');self.cache.commit();self.progress('已就緒')

    def info(self):
        return dict(version=self.manifest['version'],query_model=self.manifest.get('query_model','v21'),snapshot=self.data['snapshot'],snapshot_rows=self.data['snapshot_rows'],eligible_listings=self.data['eligible_rows'],indexed_groups=len(self.groups),areas=self.areas,topics=TOPICS,notice=self.manifest['data_notice'])

    def parse_queries(self,texts):
        baseline=parse_ml(self.models['query'],self.encoder,texts)
        if self.neural_query is None:return baseline
        from neural_query_v25 import states,parsed
        old=np.array([[2 if t in r['requirements'] else 1 if t in r['preferences'] else 0 for t in TOPICS]+[int(r['unsupported'])] for r in baseline])
        new=states(self.neural_query,self.encoder.tokenizer,texts)
        return parsed(np.where(np.array(self.query_config['mask'])[None,:],new,old))

    def score_texts(self,texts):
        if not texts:return np.empty((0,3,3))
        keys=[hashlib.sha256(t.encode('utf-8')).hexdigest() for t in texts];out=np.empty((len(texts),3,3));missing=[]
        for i,key in enumerate(keys):
            row=self.cache.execute('SELECT values_blob FROM scores WHERE source_hash=?',(key,)).fetchone()
            if row:
                a=np.frombuffer(row[0],dtype=np.float64)
                if a.size==9 and np.isfinite(a).all():out[i]=a.reshape(3,3);continue
            missing.append(i)
        for start in range(0,len(missing),64):
            ix=missing[start:start+64];batch=[texts[i] for i in ix]
            for ti,t in enumerate(TOPICS):
                a=self.models['documents'][t]
                if a['kind']=='new':p=document_probabilities(a,self.encoder,batch)
                elif a['kind']=='lexical_context':
                    full=ordered(a['document'],batch);units=[contexts(x) for x in batch];flat=sum(units,[]);cp=ordered(a['context'],flat);bounds=np.cumsum([0]+[len(x) for x in units]);context=[]
                    for j in range(len(batch)):
                        local=cp[bounds[j]:bounds[j+1]];context.append([local[:,0].max(),local[:,1].max(),local[:,2].min()])
                    p=(1-a['context_weight'])*full+a['context_weight']*np.array(context)
                else:raise ValueError('Unsupported document artifact; export a supported bundle')
                for j,i in enumerate(ix):out[i,ti]=p[j]
            assert np.isfinite(out[ix]).all()
            self.cache.executemany('INSERT OR REPLACE INTO scores VALUES (?,?)',[(keys[i],out[i].astype(np.float64).tobytes()) for i in ix]);self.cache.commit()
        return out

    def eligible_groups(self,filters):
        return select_groups(self.records,self.groups,filters)

    def search(self,query='',filters=None,semantic_override=None,limit=10):
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=30:raise ValueError('結果數須為 1–30。')
        with self.lock:
            start=time.perf_counter();hard=parse_hard(query,self.areas);applied=merge(hard['filters'],{} if filters is None else filters,self.areas)
            result=dict(version=self.manifest['version'],query=query,snapshot=self.data['snapshot'],corpus=dict(snapshot_rows=self.data['snapshot_rows'],eligible_listings=self.data['eligible_rows'],indexed_groups=len(self.groups)),hard_filters=applied,hard_parse=hard,results=[],needs_verification=[],issues=list(hard['issues']),notes=list(hard['notes']))
            if result['issues']:result['status']='needs_clarification';return result
            semantic=hard['semantic_query']
            if len(self.encoder.tokenizer.encode(semantic,add_special_tokens=False))>96:raise ValueError('請縮短設施需求敘述，分成較簡短的英文查詢。')
            if semantic_override is not None:
                if not isinstance(semantic_override,dict) or set(semantic_override)-{'requirements','preferences'}:raise ValueError('設施覆寫格式錯誤。')
                req=semantic_override.get('requirements',[]);pref=semantic_override.get('preferences',[])
                if not isinstance(req,list) or not isinstance(pref,list) or any(t not in TOPICS for t in req+pref) or set(req)&set(pref):raise ValueError('設施條件須為支援項目，且不可同時為必要與偏好。')
                parsed=dict(requirements=list(dict.fromkeys(req)),preferences=list(dict.fromkeys(pref)),unsupported=False,needs_clarification=False,source='explicit_user_override')
                result['notes'].append('設施需求以手動勾選為準，取代文字中的設施解析。')
            elif semantic and not generic_request(semantic):parsed=dict(self.parse_queries([semantic])[0],source='learned_'+self.manifest.get('query_model','v21'))
            else:parsed=dict(requirements=[],preferences=[],unsupported=False,needs_clarification=False,source='hard_filters_only')
            result['parsed']=parsed;req=parsed['requirements'];pref=parsed['preferences']
            if parsed['unsupported']:
                result['issues'].append('有目前尚不支援的必要設施／限制。機器學習判斷支援一般攜犬、可用爐具、免費過夜停車；請修正需求或明確使用手動設施選擇。');result['status']='needs_clarification';return result
            if not req and not pref and not applied:
                result['issues'].append('沒有辨識到可搜尋的條件。請補充需求，或使用條件欄位／手動設施選擇。');result['status']='needs_clarification';return result
            if not req and not pref and semantic:
                if not generic_request(semantic) and semantic_override is None:
                    result['issues'].append('文字中仍有未辨識的需求，不能只套用價格地區後當成全部符合。請檢查設施解析，或使用手動設施選擇確認。');result['status']='needs_clarification';return result
                result['notes'].append('本次未設定必要設施，結果依列出的硬條件篩選。')
            if 'nights' in applied and ('min_price' in applied or 'max_price' in applied):result['notes'].append('同時指定晚數與預算：僅保留報價晚數相同的歷史報價，避免拿月租每晚價格套用短住。')
            selected,physical=self.eligible_groups(applied);ix=np.array(sorted(selected),dtype=int)
            result['counts']=dict(after_hard_filters=physical,eligible_groups=len(ix),candidates=0,accepted=0)
            if not len(ix):result['status']='no_hard_matches';result['elapsed_seconds']=round(time.perf_counter()-start,2);return result
            qe=self.encoder.encode([semantic or 'accommodation'],normalize_embeddings=True,show_progress_bar=False)[0]
            union=set(ix[candidate_indices(self.emb[ix],self.probs[ix],self.proto,qe)])
            for t in req+pref:union.update(ix[candidate_indices(self.emb[ix],self.probs[ix],self.proto,self.centroids[TOPICS.index(t)])])
            candidates=np.array(sorted(union),dtype=int);docs=[selected[int(i)] for i in candidates];scores=self.score_texts([r['text'] for r in docs]) if req or pref else np.empty((len(docs),3,3))
            good=[];uncertain=[]
            for j,r in enumerate(docs):
                conditions={};required_pass=True;has_contradiction=False
                for t in req+pref:
                    p=scores[j,TOPICS.index(t)];gate=self.models['gates'][t];passes=gate['enabled'] and p[0]>=gate['support_threshold'] and p[1]<=gate['contradiction_threshold'];contradicted=p[1]>=.5 and p[1]>=max(p[0],p[2]);state='supported' if passes else 'contradicted' if contradicted else 'unknown'
                    conditions[t]=dict(importance='required' if t in req else 'preferred',state=state,support_score=float(p[0]),contradiction_score=float(p[1]),unknown_score=float(p[2]),source_spans=selected_spans(r['text'],t))
                    if t in req:required_pass &= passes;has_contradiction |= contradicted
                minimum=min((scores[j,TOPICS.index(t),0] for t in req),default=0.)
                preference=np.mean([scores[j,TOPICS.index(t),0] for t in pref]) if pref else 0.
                score=float(.85*minimum+.15*preference if req and pref else minimum if req else preference if pref else self.emb[candidates[j]]@qe)
                item=dict(r,conditions=conditions,score=score,duplicate_group_id=self.groups[candidates[j]]['canonical_id'],matching_duplicate_count=sum(matches(self.records[i],applied) for i in self.groups[candidates[j]]['members']))
                assert matches(item,applied)
                if required_pass:good.append(item)
                elif not has_contradiction:uncertain.append(item)
            key=lambda r:(-r['score'],r['id']);good.sort(key=key);uncertain.sort(key=key)
            result.update(results=good[:limit],needs_verification=uncertain[:min(limit,5)],status='matches' if good else 'no_confident_matches',elapsed_seconds=round(time.perf_counter()-start,2))
            result['counts'].update(candidates=len(candidates),accepted=len(good));result['notes'].append('價格是歷史報價，可能基於不同住宿晚數；結果不是即時價格或指定日期可訂承諾。')
            if req or pref:result['notes'].append('設施由文字機器學習判定；分數不是校準機率，請核對原文。偏好參與排序，不作必要篩選。')
            return result
