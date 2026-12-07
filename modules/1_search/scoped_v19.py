"""Supervised topic-local classifiers. Patterns select context, never assign labels."""
import re, json, hashlib, pickle
from pathlib import Path
import numpy as np
from scipy.sparse import hstack, csr_matrix
from sklearn.pipeline import FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

S = Path(__file__).resolve().parents[2] / 'data/processed/search'
OUT = S / 'scoped_v19'
TOPICS = ['pets', 'parking', 'kitchen']
LABELS = ['supported', 'contradicted', 'unknown']
PATTERNS = {
 'pets': r'\b(pets?|dogs?|pups?|pupp\w*|pooch\w*|animals?|canine|terrier|retriever|shepherd)\b',
 'parking': r'\b(park\w*|cars?|vehicles?|driveways?|garages?|driv\w*|taxis?)\b',
 'kitchen': r'\b(kitchen\w*|stove\w*|cook\w*|hob\w*|burners?|range|meals?|eat\w*|dine|dining|restaurants?)\b',
 'unsupported': r'\b(pool\w*|internet|wifi|wi-fi|quiet|silence|peaceful|noise|price|dollars?|costs?|views?|ocean|beach|disney\w*|charg\w*|wheelchair|accessible|bed\w*|air conditioning|hot tub|gym|washer|laundry|forbid\w*|prohibit\w*|ban\w*|pet-free|dog-free|paid|pay)\b|\$'
}

def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p, value): Path(p).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def selected_spans(text, topic):
    spans = [s.strip() for s in re.split(r'(?<=[.!?;])\s+|\n+|\s+(?:but|while|whereas|however)\s+', text, flags=re.I) if s.strip()]
    hits = [i for i, s in enumerate(spans) if re.search(PATTERNS[topic], s, re.I)]
    selected = set(hits)
    for i in hits:
        if i + 1 < len(spans) and re.match(r'(?:only|however|subject|please|prior|approval|restrictions|permission|fees?|they|it|these|this)\b', spans[i + 1], re.I):
            selected.add(i + 1)
    return [spans[i] for i in sorted(selected)]

def focus(text, topic):
    return ' '.join(selected_spans(text, topic)) or 'No topic-specific source context.'

def vectorizer():
    return FeatureUnion([
        ('word', TfidfVectorizer(ngram_range=(1, 3), sublinear_tf=True, max_features=24000)),
        ('char', TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5), sublinear_tf=True, max_features=24000))])

def representation(vec, encoder, texts, fit=False):
    lexical = vec.fit_transform(texts) if fit else vec.transform(texts)
    semantic = encoder.encode(texts, normalize_embeddings=True, show_progress_bar=False, batch_size=64)
    return hstack([lexical, csr_matrix(semantic)], format='csr')

def predict_model(artifact, encoder, texts):
    inputs = [focus(t, artifact['topic']) for t in texts] if artifact['scoped'] else texts
    x = representation(artifact['features'], encoder, inputs)
    return artifact['model'].predict_proba(x)

def parse(artifact, encoder, queries):
    states = {}
    for topic, a in artifact['models'].items():
        probs = predict_model(a, encoder, queries)
        states[topic] = a['model'].classes_[probs.argmax(1)]
    result = []
    for i, q in enumerate(queries):
        req = [t for t in TOPICS if states[t][i] == 'required']
        pref = [t for t in TOPICS if states[t][i] == 'preferred']
        unsupported = bool(states['unsupported'][i])
        result.append(dict(requirements=req, preferences=pref, unsupported=unsupported,
                           needs_clarification=bool(unsupported or not req),
                           source_context={t:selected_spans(q,t) for t in TOPICS + ['unsupported']}))
    return result

def document_probabilities(artifact, encoder, texts):
    p = predict_model(artifact, encoder, texts)
    return p[:, [list(artifact['model'].classes_).index(l) for l in LABELS]]

def exact(p, row):
    return (set(p['requirements']) == set(row['required']) and set(p['preferences']) == set(row['preferred'])
            and p['unsupported'] == row['unsupported']
            and p['needs_clarification'] == bool(row.get('needs_clarification', row['unsupported'] or not row['required'])))
