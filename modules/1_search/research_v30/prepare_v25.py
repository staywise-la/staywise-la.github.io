"""Freeze training, validation and a new prospective query test for neural adaptation."""
from scoped_v19 import S,read,write,digest
OUT=S/'neural_query_v25'
def row(q,r=(),p=(),u=False):return dict(query=q,required=list(r),preferred=list(p),unsupported=u)

def main():
    assert not OUT.exists();OUT.mkdir()
    # Previously opened tests are explicitly development now.
    train=read(S/'semantic_v24/query_train.json')+read(S/'semantic_v24/query_test.json')+read(S/'retrieval_v23/fresh_queries.json')
    val=read(S/'semantic_v24/query_validation.json')
    extra=[]
    carers=['my sister','a trusted friend','a boarding kennel','our neighbours','a professional pet sitter','my parents']
    endings=[('A working stove is essential.',['kitchen'],[]),('I need free parking through the night.',['parking'],[]),('A stove is a must; free overnight parking is a bonus.',['kitchen'],['parking'])]
    for carer in carers:
        for phrase in [f'Our dog will be cared for by {carer} while we travel.',f'We arranged for {carer} to look after the puppy at home.',f'The dog is not coming; {carer} will watch him.']:
            for end,r,p in endings:extra.append(row(phrase+' '+end,r,p))
    for phrase in ['This holiday is for humans only; our dog will stay behind.','The dog is joining us, so the host must allow him.','Our dog may come along, but pet access is only a preference.']:
        for end,r,p in endings:extra.append(row(phrase+' '+end,r+(['pets'] if 'must allow' in phrase else []),p+(['pets'] if 'only a preference' in phrase else [])))
    train+=extra;train=list({r['query']:r for r in train}.values());assert not {r['query'] for r in train}&{r['query'] for r in val}
    test=[
row('We have organised a holiday for the dog at a boarding centre, separate from ours. Our rental needs a stove.',['kitchen']),
row('My aunt has volunteered to keep our spaniel during the trip. We need a free place to park until morning.',['parking']),
row('The puppy is being looked after back in our hometown. A hob is necessary, but free overnight parking would only be a perk.',['kitchen'],['parking']),
row('Our dog has other accommodation sorted out. We cannot do without a stove and complimentary overnight parking.',['kitchen','parking']),
row('There will be no animal in our travel party. I need a cooking burner.',['kitchen']),
row('We are travelling without the dog this time. The car, however, needs somewhere free to stay overnight.',['parking']),
row('We need somewhere that accepts our spaniel as an overnight guest. A stove would be nice but optional.',['pets'],['kitchen']),
row('Our puppy is coming on the road trip, so permission for him to sleep in the rental is essential.',['pets']),
row('I cannot make this trip unless my dog can stay indoors with me and I can use a stove.',['pets','kitchen']),
row('We require a host who admits our dog and an overnight parking spot with no charge.',['pets','parking']),
row('Dog access is merely a nice-to-have because we have a backup sitter. Cooking on a hob is non-negotiable.',['kitchen'],['pets']),
row('We can travel without the dog if necessary, although a pet-friendly place would be lovely. We must have free overnight parking.',['parking'],['pets']),
row('Both stove access and permission to bring the dog are essential; complimentary overnight parking is only a wish.',['pets','kitchen'],['parking']),
row('The dog must be welcome. I would enjoy a stove and free overnight parking, but neither is required.',['pets'],['kitchen','parking']),
row('We need to leave the vehicle until sunrise without a fee. A stove is a preference and we have no pet requirements.',['parking'],['kitchen']),
row('I am not requesting parking or animal access. All I need is a usable cooking hob.',['kitchen']),
row('Our meals will come from restaurants, so a stove is unnecessary. A dog-friendly rental with free overnight parking is essential.',['pets','parking']),
row('Please find a stove I may use, but no particular parking arrangements are needed. Our dog stays with us at the rental.',['pets','kitchen']),
row('I want a rental that refuses all visiting dogs. A place welcoming dogs will not work.',[],[],True),
row('Dog admission is necessary, and a strict ban on all guest dogs is also necessary.',['pets'],[],True),
row('A swimming pool is mandatory; a stove would be useful but optional.',[],['kitchen'],True),
row('We require an overnight parking bay, and paying a nightly fee is fine.',[],[],True),
row('Free overnight parking would be pleasant, but I have no mandatory amenities.',[],['parking']),
row('I need to bring my dog. A sea view would be a bonus, not a requirement.',['pets'])]
    assert not {r['query'] for r in test}&{r['query'] for r in train+val}
    write(OUT/'train.json',train);write(OUT/'validation.json',val);write(OUT/'test.json',test)
    write(OUT/'protocol.json',dict(date='2026-12-06',hashes={n:digest(OUT/n) for n in ['train.json','validation.json','test.json']},
       baseline_sha256=digest(S/'serving_integrated_v22/models.pkl'),architecture='Full query MiniLM mean pooling plus three 3-state topic heads and binary unsupported head. Compare frozen encoder versus last-two-layer adaptation; no rule-generated inference.',
       options=dict(train_layers=[0,2],epochs=5,batch_size=24,encoder_lr=2e-5,head_lr=3e-4,seed=251206),
       selection='Validation-only per-head blend with old v21 parser (16 masks). Require original 80 exact >= baseline, total validation exact >= baseline. Maximize exact then unsupported recall then fewer neural heads; baseline retained on ties. Freeze checkpoints before test.',
       test_policy='24 fresh AI-authored queries, not human population accuracy. Old v23/v24 tests now development. No fitting or threshold selection on new test. Deployment requires fresh exact improvement without more missed unsupported requests.',
       train_count=len(train),validation_count=len(val),test_count=len(test),added_context_examples=len(extra)))
    print('PREPARED',len(train),len(val),len(test),flush=True)

if __name__=='__main__':main()
