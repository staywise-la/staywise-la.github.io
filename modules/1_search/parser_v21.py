"""Learn with full-query semantics always present; scoped text is an extra feature."""
from scoped_v19 import *
OUT21=S/'parser_v21'

def inputs(artifact,encoder,queries):
    # The complete query survives even when the topic-span selector finds nothing.
    return representation(artifact['full_features'],encoder,queries)

def predict(artifact,encoder,queries):
    full=inputs(artifact,encoder,queries);states={}
    for t,a in artifact['topics'].items():
        local=a['features'].transform([focus(q,t) for q in queries])
        x=hstack([full,local*a['local_weight']],format='csr')
        states[t]=a['model'].predict(x)
    out=[]
    for i,q in enumerate(queries):
        req=[t for t in TOPICS if states[t][i]=='required'];pref=[t for t in TOPICS if states[t][i]=='preferred'];u=bool(states['unsupported'][i])
        out.append(dict(requirements=req,preferences=pref,unsupported=u,needs_clarification=bool(u or not req),full_query_retained=True))
    return out
