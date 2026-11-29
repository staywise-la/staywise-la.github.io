import numpy as np
from scipy.sparse import csr_matrix
from audit_retrieval_generalization import brands, normalized_words, nearest

def test_brand_boundaries_and_case():
    assert brands('BLUEGROUND | Nice apartment')=={'blueground'}
    assert not brands('bluegrounded apartment')
    assert brands('A home by Stay Awhile Villas.')=={'stay awhile villas'}

def test_text_normalization_preserves_negation():
    assert normalized_words('Unit 12: NO kitchen!')=='unit no kitchen'

def test_nearest_cosine_and_batch_boundaries():
    a=csr_matrix(np.array([[1.,0.],[0.,1.],[0.,0.]]))
    b=csr_matrix(np.array([[0.,1.],[1.,0.]]))
    score,index=nearest(a,b,batch=2)
    assert np.allclose(score,[1,1,0])
    assert index[:2].tolist()==[1,0]
