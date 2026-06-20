"""benchmarks/ - report/deck evidence: model comparison + subsystem metrics.

These scripts compute COMPREHENSIVE, honest performance numbers for the deck:
  model_benchmark.py - transformer vs classical ML (RF/SVM/KNN/GB/...) under
                       cross-condition (leave-one-load-out) CWRU validation.
  rag_eval.py        - retrieval + grounding metrics for the RAG advisor.
  xai_eval.py        - faithfulness / agreement / stability for the XAI layer.
  physics_eval.py    - physics-expert detection accuracy on labelled CWRU.
  website_eval.py    - static-site payload / dependency / a11y measurements.

All write JSON to benchmarks/results/ and tables to benchmarks/results/*.md.
ASCII-only console output (Windows cp1252 safe).
"""
