"""Deterministic candidate routes; no labels or amenity oracle at inference."""
import numpy as np
from scipy.special import softmax

def top(scores, count):
    return np.argsort(-scores, kind='stable')[:count]

def retrieve(emb, probs, proto, centroids, query_vector, topic_indices, count=100, joint=False):
    union=set()
    for vector in [query_vector]+[centroids[t] for t in topic_indices]:
        union.update(top(emb@vector,count))
        union.update(top(probs@softmax(vector@proto.T/.05),count))
    if joint and len(topic_indices)>1:
        # Rank normalization prevents a high-scale topic overwhelming another.
        ranks=[]
        for t in topic_indices:
            values=probs@softmax(centroids[t]@proto.T/.05)
            from scipy.stats import rankdata
            ranks.append(rankdata(values,method='average')/len(values))
        union.update(top(np.min(ranks,axis=0),count))
    return np.array(sorted(union),dtype=int)
