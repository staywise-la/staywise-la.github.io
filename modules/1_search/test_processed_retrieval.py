import numpy as np
import pandas as pd
from processed_retrieval import component_ids, split_for, query_weights, probabilities, rank_percentiles


def test_components_link_ids_and_descriptions_transitively_across_dates():
    frame = pd.DataFrame({'id': ['100', '100', '200', '300', '400', '500'],
                          'description_clean': ['old', 'new', 'new', 'old', None, None]})
    components = component_ids(frame)
    assert len({components[i] for i in ['100', '200', '300']}) == 1
    assert components['400'] != components['500']
    assert split_for(components['100']) == split_for(components['300'])
    assert components == component_ids(frame.iloc[::-1])


def test_query_mapping_uses_semantics_not_answer_labels():
    prototypes = np.eye(3)
    weights = query_weights(np.array([[0., 1., 0.]]), prototypes)
    assert weights.argmax() == 1
    assert np.allclose(weights.sum(axis=1), 1)


def test_probability_prediction_cannot_read_heldout_labels():
    class Estimator:
        def predict_proba(self, x):
            return np.column_stack([1-x[:,0],x[:,0]])
    model = {'models': {'dense': [Estimator()]}}
    original = pd.DataFrame({'input_text':['same text'], 'pool':[True]})
    altered = pd.DataFrame({'input_text':['same text'], 'pool':[False]})
    embeddings = np.array([[.3,.7]])
    assert np.array_equal(probabilities(model,'dense',original,embeddings),
                          probabilities(model,'dense',altered,embeddings))


def test_rank_ties_do_not_create_artificial_preference():
    ranks = rank_percentiles(np.array([[0.,0.,3.]]))
    assert ranks[0,0] == ranks[0,1] < ranks[0,2]
