"""Release only the query component that passed predeclared acceptance checks."""
import shutil,sqlite3
from scoped_v19 import S,read,write,digest

def main():
    source=S/'serving_integrated_v22';out=S/'serving_integrated_v30';audit=S/'candidate_v30'
    evaluation=read(audit/'evaluation.json');assert evaluation['query']['accept']
    assert not evaluation['documents']['parking']['accept'] and not evaluation['documents']['kitchen']['accept']
    assert not out.exists();out.mkdir()
    frozen=read(S/'neural_query_v27/frozen.json');assert all(digest(S/'neural_query_v27'/n)==h for n,h in frozen['files'].items())
    manifest=read(source/'manifest.json');assert all(digest(source/n)==h for n,h in manifest['files'].items())
    for name in manifest['files']:shutil.copy2(source/name,out/name)
    shutil.copy2(S/'neural_query_v27/query.pt',out/'query.pt')
    cfg=read(S/'neural_query_v27/selection.json');write(out/'query_config.json',dict(layers=cfg['layers'],mask=cfg['mask'],epoch=cfg['epoch']))
    manifest.update(version='integrated-v30',query_model='v27_hybrid',query_adapter='neural_v27',release_note='Only pets/kitchen query heads use fine-tuned MiniLM. Parking/unsupported query heads, all document models, retrieval index and hard filters retained. Reference queries are v22 baseline references, not new parser expectations.')
    manifest['files'].update({n:digest(out/n) for n in ['query.pt','query_config.json']});write(out/'manifest.json',manifest)
    for path in source.glob('scores-*.sqlite'):
        # Document models unchanged; safely copy cache using SQLite snapshot backup.
        with sqlite3.connect(path) as src,sqlite3.connect(out/path.name) as dest:src.backup(dest)
    write(audit/'release_decision.json',dict(version='integrated-v30',query_component='neural_query_v27',documents='retain v22',retrieval='retain v22',evaluation_sha256=digest(audit/'evaluation.json'),manifest_sha256=digest(out/'manifest.json'),baseline_preserved=True))
    print(out,flush=True)

if __name__=='__main__':main()
