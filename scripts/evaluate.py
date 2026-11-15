"""Small deterministic mock-retrieval sanity check; not an LLM quality benchmark."""
import json, pathlib, sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'backend'))
from app.provider import mock_embedding
cases=json.loads((pathlib.Path(__file__).resolve().parents[1]/'evals/cases.json').read_text())
passed=0
for case in cases:
    similarity=sum(a*b for a,b in zip(mock_embedding(case['document']),mock_embedding(case['question'])))
    matched=similarity>0.15
    ok=matched==case['expected_match'];passed+=ok
    print(json.dumps({'question':case['question'],'cosine_similarity':round(similarity,4),'expected_match':case['expected_match'],'pass':ok}))
print(f'{passed}/{len(cases)} mock retrieval checks passed. This does not measure answer correctness.')
raise SystemExit(0 if passed==len(cases) else 1)
