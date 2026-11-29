import test from 'node:test';
import assert from 'node:assert/strict';
import module, { requestSearch, validResults } from '../web/app/modules/search.js';

const listing = {id:'9007199254740993',name:'A stay',text:'Dogs allowed.',accommodates:2,bedrooms:1,n_reviews:3,price:100,rating:4.5,min_nights:1,is_bookable_next_year:true};
const response = () => ({ok:true,model:'minilm-cross-encoder-v6',results:[{listing_id:listing.id,listing:{...listing},score:.7,why:'Check rules.'}],ms:10});

test('large IDs remain strings and invalid API records are rejected', () => {
  assert.equal(validResults(response())[0].listing_id, listing.id);
  const bad=response();bad.results[0].listing.accommodates='<img onerror=alert(1)>';
  assert.equal(validResults(bad), null);
  const duplicate=response();duplicate.results.push(duplicate.results[0]);
  assert.equal(validResults(duplicate),null);
  assert.equal(validResults({ok:true,results:[]}),null);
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

test('an older response cannot overwrite a newer query', async () => {
  const input={value:''}, results={innerHTML:''}, form={addEventListener:(_name,fn)=>{form.submit=fn;}};
  const el={innerHTML:'',querySelector:selector=>({'input':input,'#results':results,'form':form}[selector]),querySelectorAll:()=>[]};
  const pending=[];
  const ctx={esc:String,params:()=>new URLSearchParams(),setParam:()=>{},byId:new Map(),
    api:{connected:()=>true,search:()=>new Promise(resolve=>pending.push(resolve))},
    listingCard:row=>row.name};
  module.render(el,ctx);
  input.value='old';form.submit({preventDefault(){}});
  input.value='new';form.submit({preventDefault(){}});
  const newer=response();newer.results[0].listing.name='New result';pending[1](newer);
  await new Promise(resolve=>setImmediate(resolve));
  pending[0](response());await new Promise(resolve=>setImmediate(resolve));
  assert.ok(results.innerHTML.includes('New result'));
  assert.equal(ctx.byId.get(listing.id).name,'New result');
});
