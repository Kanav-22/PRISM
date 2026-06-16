# PRISM_BEST -- cloud deployment runbook

This deploys the **cloud demo**: the full product (physics + transformer model +
RAG advisor + the static site) on a public URL, backed by the hosted Supabase DB.

> Two distinct targets -- do not conflate. (1) The **lab PC** runs full PRISM
> on-site watching the DAQ folder (that is the real production; not covered here).
> (2) This **cloud demo** lets anyone open the site and upload a recording.

**Decision (fixed): the model is MANDATORY in the deploy.** The torch stack needs
~1-2 GB image + real RAM, so the cloud demo goes on a host with enough memory:

| Host | Free? | Full model? | Verdict |
|---|---|---|---|
| **Hugging Face Spaces (Docker)** | yes (~16 GB RAM) | yes | **Recommended** (free + full model) |
| Render / Railway / Fly (paid tier) | no (~$7+/mo) | yes | Use if you want a production-shaped host |
| Render free (512 MB) | yes | NO -- OOMs on torch | Not usable for the full model |
| Vercel | yes | NO -- serverless, no heavy Python | Frontend only; cannot host this backend |

Everything in the repo is ready: a `Dockerfile` (CPU-only torch, builds the RAG
store at image time), `.dockerignore`/`.gitignore` (secrets + big data excluded),
and tiny in-image model checkpoints (`model/saved/*.pt`, ~1.6 MB).

---

## A. One-time prep (already done in the repo)
- `Dockerfile` -- full-stack image, serves `uvicorn api.main:app` on port 7860.
- `.gitignore` / `.dockerignore` -- exclude `.env`, raw `data/`, `node_modules`,
  the archived React console, scratch. The 1.6 MB model `*.pt` files ARE committed.
- `.env.example` -- the exact env vars the host needs (see secrets below).

## B. Secrets to set on the host (NEVER commit these)
From your `.env` (and Supabase project settings):
- `PRISM_STORAGE_BACKEND=postgres`
- `SUPABASE_DB_URL=...` -- the **Session pooler** URI (IPv4), NOT `db.<ref>.supabase.co`
  (IPv6-only). Supabase -> Settings -> Database -> Connection string -> Session pooler.
- `PRISM_AUTH_SECRET=...` -- a stable 64-hex secret (`python -c "import secrets;print(secrets.token_hex(32))"`).
- `GROQ_API_KEY=...` -- optional (advisor falls back to a template without it).

## C. Deploy to Hugging Face Spaces (recommended)

1. **Make it a git repo + first commit** (from the repo root):
   ```
   git init
   git add .
   git commit -m "PRISM_BEST: cloud-deploy ready"
   ```
   Confirm `.env` is NOT staged: `git status` must not list `.env`.

2. **Create the Space**: huggingface.co -> New Space -> SDK = **Docker** ->
   (blank template). Add a `README.md` at the repo root with this frontmatter so
   the Space boots the Docker image on the right port:
   ```
   ---
   title: PRISM BEST
   emoji: 
   colorFrom: green
   colorTo: gray
   sdk: docker
   app_port: 7860
   pinned: false
   ---
   ```

3. **Add the secrets** (Space -> Settings -> Variables and secrets) from section B.

4. **Push**:
   ```
   git remote add space https://huggingface.co/spaces/<you>/<space-name>
   git push space main          # (HF prompts for a write token as the password)
   ```
   The Space builds the image (~5-10 min the first time: torch + the RAG ingest).

5. **Smoke test** (Space URL):
   - `/health` -> `{"status":"ok","storage_backend":"postgres","model_stage":"transferred"}`
   - `/` loads the site; sign up; pick a bearing; Workbench -> upload a `.txt` -> diagnosis.
   - `/diagnoses` shows the new row (persisted to Supabase).

## D. Alternative: Render / Railway (paid, production-shaped)
Same Docker image. Render: New -> Web Service -> "Deploy from a Git repo" ->
Docker -> set the env vars from B -> instance type with >= 1 GB RAM (NOT free).
Render sets `$PORT`; the Dockerfile already honours it. Railway is equivalent.

## E. Notes / caveats
- **Filesystem is ephemeral** on Spaces -- fine, because all state is in Supabase.
  Uploaded files go to a temp dir and are deleted after diagnosis.
- **WebSocket** (`/ws` live dashboard feed): HF Spaces Docker proxies WS; if a host
  does not, the dashboard's live feed degrades gracefully (HTTP upload->diagnose
  still works; the client retries with backoff).
- **Watcher** (`api.watcher_in_server: true`): harmless on cloud -- it idle-scans an
  empty folder and also powers the `/upload` live path. Set false in `config.yaml`
  for a slightly lighter container if you only use `/api/diagnose`.
- **Supabase tables** auto-create on first connect (users/recordings/diagnoses/
  user_setups). Nothing to provision by hand.
- **Model** ships in-image (`model/saved/transfer_best.pt`) -- no download, no LFS.
