import test from 'node:test';
import assert from 'node:assert/strict';
import module, { requestSearch, validResults } from '../web/app/modules/search.js';

const listing = {id:'9007199254740993',name:'A stay',text:'Dogs allowed.',neighbourhood:'Venice',room_type:'Entire home/apt',
  accommodates:2,bedrooms:1,n_reviews:3,price:100,rating:4.5,min_nights:1,is_bookable_next_year:true,
  conditions:{pets:{importance:'required',state:'supported',source_spans:['Dogs allowed.']}}};
const response = (status='matches') => ({ok:true,version:'integrated-v30',status,message:'English message.',
  original_messages:{issues:[],notes:['價格是歷史報價']},hard_filters:{areas:['Venice'],max_price:200},
  parsed:{requirements:['pets'],preferences:[]},counts:{after_hard_filters:5,eligible_groups:4,candidates:3,accepted:1},
  results:[{...listing}],needs_verification:[{...listing,id:'2',conditions:{pets:{importance:'required',state:'unknown'}}}],
  elapsed_seconds:2.5});

test('large IDs remain strings and invalid API records are rejected', () => {
  assert.equal(validResults(response()).results[0].id, listing.id);
  const bad=response();bad.results[0].accommodates='<img onerror=alert(1)>';
  assert.equal(validResults(bad), null);
  const duplicate=response();duplicate.results.push(duplicate.results[0]);
  assert.equal(validResults(duplicate),null);
  const numericId=response();numericId.results[0].id=9007199254740993;
  assert.equal(validResults(numericId),null);
  assert.equal(validResults({ok:true,version:'integrated-v30',status:'unknown_status',results:[]}),null);
  assert.equal(validResults({ok:true,results:[]}),null);
});

test('all four statuses are accepted, with or without results', () => {
  for (const status of ['matches','needs_clarification','no_hard_matches','no_confident_matches']) {
    const r=response(status); if (status!=='matches') {r.results=[];r.needs_verification=[];}
    assert.equal(validResults(r).status, status);
  }
});

test('a v6 response still works, so rolling back config.js is one line', () => {
  const v6={ok:true,model:'minilm-cross-encoder-v6',ms:10,
    results:[{listing_id:listing.id,listing:{...listing,conditions:undefined},score:.7,why:'Check rules.'}]};
  const valid=validResults(v6);
  assert.equal(valid.status,'matches');assert.equal(valid.results[0].id,listing.id);assert.deepEqual(valid.verify,[]);
});

test('configured API is used; same-origin demo otherwise; no keyword fallback', async () => {
  let used=false;
  assert.equal((await requestSearch('dog',{connected:()=>true,search:async()=>{used=true;return response();}},()=>{throw Error('must not fetch');})).ok,true);
  assert.equal(used,true);
  const result=await requestSearch('dog',{connected:()=>false},async(url, options)=>{
    assert.equal(url,'/api/search');assert.equal(JSON.parse(options.body).query,'dog');
    return {ok:false,status:404};
  });
  assert.equal(result.ok,false);
});

function mount(search) {
  const input={value:''}, results={innerHTML:''}, form={addEventListener:(_name,fn)=>{form.submit=fn;}};
  const el={innerHTML:'',querySelector:selector=>({'input':input,'#results':results,'form':form}[selector]),querySelectorAll:()=>[]};
  const ctx={esc:String,params:()=>new URLSearchParams(),setParam:()=>{},byId:new Map(),
    api:{connected:()=>true,search},listingCard:(row,extra)=>row.name+extra};
  module.render(el,ctx);
  const submit=async q=>{input.value=q;form.submit({preventDefault(){}});await new Promise(r=>setImmediate(r));};
  return {results,ctx,submit};
}

test('parsed conditions, both lists and the panel section are shown', async () => {
  const {results,ctx,submit}=mount(async()=>response());
  await submit('dog in Venice');
  for (const text of ['Area: Venice','Price ≤ $200','Must: Bring a dog','Matches · 1','Needs checking · 1','English message.','5 listings pass'])
    assert.ok(results.innerHTML.includes(text), text);
  assert.ok(ctx.byId.has('2'), 'needs-verification listings open in the panel too');
  assert.deepEqual(ctx.lastSearch, {query:'dog in Venice', ids:[listing.id,'2']}, 'the Fair price tab lists this search only');
  const panel=module.detail(ctx.byId.get(listing.id),ctx);
  assert.ok(panel.includes('Counted as a match') && panel.includes('“Dogs allowed.”'));
  assert.ok(module.detail(ctx.byId.get('2'),ctx).includes('Needs checking'));
});

test('a busy backend (HTTP 429) gets its own message', async () => {
  const {results,submit}=mount(async()=>({ok:false,reason:'http_429'}));
  await submit('dog');
  assert.ok(results.innerHTML.includes('busy'));
});

test('an older response cannot overwrite a newer query', async () => {
  const pending=[];
  const {results,ctx,submit}=mount(()=>new Promise(resolve=>pending.push(resolve)));
  await submit('old'); await submit('new');
  const newer=response();newer.results[0].name='New result';pending[1](newer);
  await new Promise(resolve=>setImmediate(resolve));
  pending[0](response());await new Promise(resolve=>setImmediate(resolve));
  assert.ok(results.innerHTML.includes('New result'));
  assert.equal(ctx.byId.get(listing.id).name,'New result');
});
