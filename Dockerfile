# =============================================================================
# PRISM_BEST -- full-stack cloud image (physics + transformer model + RAG advisor
# + the zero-build static site). Built for Hugging Face Spaces (Docker SDK,
# app_port 7860) and works on any Docker host (Render / Railway / Fly).
#
# The model checkpoints (model/saved/*.pt) are ~1.6 MB and ship in-image, so the
# model is available with NO download step. The heavy weight is torch itself --
# installed CPU-only below to avoid the multi-GB CUDA wheels.
#
# Runtime config comes from env (set as Space/host SECRETS, never baked in):
#   PRISM_STORAGE_BACKEND=postgres   SUPABASE_DB_URL=...   (hosted DB)
#   PRISM_AUTH_SECRET=...            (stable token signing key)
#   GROQ_API_KEY=...                 (optional: hosted-LLM advisor; template otherwise)
# =============================================================================
FROM python:3.12-slim

# build tools + OpenMP runtime that numpy/scipy/torch link against
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 1) CPU-only torch FIRST (keeps the image ~1-2 GB instead of 5 GB+ with CUDA).
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch

# 2) the rest of the deps (torch is already satisfied, so it is not re-pulled).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 3) app code + static site + model checkpoints + RAG knowledge + config.
COPY . .

# 4) build the RAG vector store from rag/knowledge/ at IMAGE BUILD time (the
#    advisor needs it for grounded, cited advice; keeps it out of git).
RUN python -m rag.ingest || echo "[build] rag.ingest skipped (advisor falls back to template)"

# cloud defaults; the host injects the real secrets as env at runtime.
ENV PRISM_STORAGE_BACKEND=postgres \
    PYTHONUNBUFFERED=1

# HF Spaces routes to app_port 7860; honour $PORT if the host sets one.
EXPOSE 7860
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
