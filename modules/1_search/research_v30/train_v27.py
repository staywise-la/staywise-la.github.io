"""Validation-guided next experiment: adapt all six transformer layers.

v25 test is still unopened. Keep it reserved across both architecture trials;
all comparisons and checkpoint selection use validation only.
"""
from scoped_v19 import S,read,write,digest
import train_v25

def main():
    old=S/'neural_query_v25';out=S/'neural_query_v27';assert not out.exists();assert (old/'frozen.json').exists()
    assert read(old/'selection.json')['method']=='baseline'
    out.mkdir()
    for name in ['train.json','validation.json','test.json']:(out/name).write_bytes((old/name).read_bytes())
    p=read(old/'protocol.json');p['architecture']='Full-query MiniLM, all six transformer blocks adapted; embedding table frozen. Same four heads and validation-only baseline blend.'
    p['options']=dict(train_layers=[6],epochs=8,batch_size=24,encoder_lr=1e-5,head_lr=3e-4,seed=271206)
    p['predecessor']=dict(selection=read(old/'selection.json'),audit_sha256=digest(old/'training_audit.json'),test_still_unopened=True)
    p['hashes']={n:digest(out/n) for n in ['train.json','validation.json','test.json']};write(out/'protocol.json',p)
    train_v25.OUT=out;train_v25.main()

if __name__=='__main__':main()
