# RAG advisor evaluation

- Gold set: 24 question->source pairs over the indexed corpus
- Index: 28 docs / 242 chunks / ~20638 tokens; embed=all-MiniLM-L6-v2 (384-d)

## Retrieval metrics (k=4)

| Metric | Value |
|---|---|
| Hit-rate@4 | 0.917 |
| Precision@4 | 0.594 |
| Recall@4 | 0.688 |
| MRR | 0.729 |
| nDCG@4 | 0.786 |
| Mean top-1 similarity | 0.586 |
| Retrieval latency (mean) | 861.6 ms |
| Retrieval latency (p95) | 1921.5 ms |

## Grounding discipline

| Metric | Value |
|---|---|
| Citation coverage (cited subset of retrieved) | 1.000 |
| Context relevance (mean retrieved similarity) | 0.626 |
| Hallucinated sources | 0 |