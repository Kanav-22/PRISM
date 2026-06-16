"""
advisor.py - turn a LIVE diagnosis into cited, standards-grounded, machine-specific
advice. Non-gimmicky RAG (V1 post-mortem #3): it is handed the actual numbers the
physics/model produced (verdict, matched fault frequencies, ISO zone, health index,
counterfactual), retrieves the most relevant indexed knowledge, and returns advice
that CITES its sources. It never invents - generation is grounded in retrieved text.

Generation backends (config rag.llm_backend): 'template' (offline/free, default),
'groq'/'anthropic' (API, needs the key in env rag.api_key_env), 'ollama' (local).
Retrieval/grounding/citations are identical across backends.

ASCII-only console output.
"""
from __future__ import annotations

import os

from config import load_config
from rag.ingest import get_collection


# --- build a retrieval query from the diagnosis -------------------------------

def _diag_get(diag, key, default=None):
    return diag.get(key, default) if isinstance(diag, dict) else getattr(diag, key, default)


def build_query(diag: dict) -> str:
    parts = []
    verdict = _diag_get(diag, "verdict")
    if verdict and verdict != "healthy":
        parts.append(f"{verdict.replace('_', ' ')} bearing fault diagnosis and corrective action")
    elif verdict == "healthy":
        parts.append("healthy bearing acceptable vibration maintenance")
    for m in (_diag_get(diag, "matched", []) or [])[:4]:
        lab = m.get("label", "") if isinstance(m, dict) else str(m)
        parts.append(lab)
    zone = _diag_get(diag, "iso_zone")
    if zone:
        parts.append(f"ISO 20816 vibration severity zone {zone}")
    if _diag_get(diag, "severity"):
        parts.append(f"{_diag_get(diag, 'severity')} severity recommended maintenance")
    return "; ".join(p for p in parts if p) or "bearing vibration diagnosis"


def diagnosis_from_physics(d) -> dict:
    """Adapt a physics.diagnose.Diagnosis (or similar) to the advisor's dict."""
    matched = [{"label": m.get("label"), "hz": m.get("peak_hz")}
               for m in sorted(getattr(d, "matches", []) or [],
                               key=lambda x: -x.get("amp", 0))[:5]]
    iso = getattr(d, "iso", None)
    return {
        "verdict": getattr(d, "verdict", None),
        "severity": getattr(d, "severity", None),
        "health_index": getattr(d, "health_index", None),
        "shaft_rpm": (getattr(d, "shaft", {}) or {}).get("rpm"),
        "iso_zone": iso.get("zone") if isinstance(iso, dict) else None,
        "matched": matched,
    }


# --- retrieval ----------------------------------------------------------------

def retrieve(query: str, *, cfg=None, n_results=None) -> list[dict]:
    cfg = cfg or load_config()
    n = n_results or int(cfg["rag"]["n_results"])
    col = get_collection(cfg)
    res = col.query(query_texts=[query], n_results=n)
    out = []
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    dists = res.get("distances", [[None]])[0]
    for doc, meta, dist in zip(docs, metas, dists):
        out.append({"text": doc, "source": (meta or {}).get("source", "?"),
                    "distance": dist})
    return out


# --- generation ---------------------------------------------------------------

def _ascii(text: str) -> str:
    """ASCII-safe for cp1252 consoles; map common chars, drop the rest."""
    for bad, good in {"–": "-", "—": "-", "’": "'", "“": '"', "”": '"',
                      "²": "^2", "°": "deg", "×": "x", "±": "+/-", "≈": "~",
                      "·": "*", "→": "->", "μ": "u", "•": "-"}.items():
        text = text.replace(bad, good)
    return text.encode("ascii", "replace").decode("ascii")


def _snippet(text: str, n: int = 200) -> str:
    t = _ascii(" ".join(text.split()))
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "..."


def _format_numbers(diag: dict) -> str:
    bits = []
    v = _diag_get(diag, "verdict")
    if v:
        bits.append(f"verdict={v}")
    if _diag_get(diag, "severity"):
        bits.append(f"severity={_diag_get(diag, 'severity')}")
    hi = _diag_get(diag, "health_index")
    if hi is not None:
        bits.append(f"health_index={hi:.0f}/100")
    rpm = _diag_get(diag, "shaft_rpm")
    if rpm:
        bits.append(f"shaft={rpm:.0f}rpm")
    if _diag_get(diag, "iso_zone"):
        bits.append(f"ISO_zone={_diag_get(diag, 'iso_zone')}")
    return ", ".join(bits)


def _generate_template(diag, retrieved) -> str:
    lines = ["DIAGNOSIS: " + (_format_numbers(diag) or "n/a")]
    matched = _diag_get(diag, "matched", []) or []
    if matched:
        lines.append("Matched fault frequencies: " + ", ".join(
            f"{m.get('label')} ~ {m.get('hz'):.1f} Hz" for m in matched[:4]
            if m.get("hz") is not None))
    cf = _diag_get(diag, "counterfactual")
    if cf:
        lines.append(f"Counterfactual (what would read healthy): {cf}")
    lines.append("")
    lines.append("GUIDANCE (grounded in indexed sources):")
    for r in retrieved:
        lines.append(f"  - {_snippet(r['text'])}  [{r['source']}]")
    return "\n".join(lines)


def _generate_llm(diag, retrieved, cfg, backend) -> str:
    """API/local LLM generation grounded in retrieved context. Raises on failure
    so advise() can fall back to the template."""
    context = "\n\n".join(f"[{r['source']}] {r['text']}" for r in retrieved)
    sys_prompt = ("You are a rotating-machinery vibration analyst for the ZHT1 rotor "
                  "test bench. Give concise, actionable maintenance advice. Use ONLY "
                  "the provided context; cite sources in square brackets like [file]. "
                  "Reference the specific diagnosis numbers. ASCII only.")
    user = (f"Diagnosis numbers: {_format_numbers(diag)}.\n"
            f"Matched fault frequencies: "
            f"{[ (m.get('label'), m.get('hz')) for m in (_diag_get(diag,'matched',[]) or []) ]}.\n\n"
            f"Context:\n{context}\n\nAdvice:")
    model = cfg["rag"]["llm_model"]
    key = os.environ.get(cfg["rag"]["api_key_env"], "")
    if backend == "groq":
        import groq
        if not key:
            raise RuntimeError(f"{cfg['rag']['api_key_env']} not set")
        client = groq.Groq(api_key=key)
        r = client.chat.completions.create(model=model, messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user}], temperature=0.2, max_tokens=400)
        return r.choices[0].message.content.strip()
    if backend == "anthropic":
        import anthropic
        if not key:
            raise RuntimeError(f"{cfg['rag']['api_key_env']} not set")
        client = anthropic.Anthropic(api_key=key)
        r = client.messages.create(model=model, max_tokens=400, system=sys_prompt,
                                    messages=[{"role": "user", "content": user}])
        return r.content[0].text.strip()
    if backend == "ollama":
        import ollama
        r = ollama.chat(model=model, messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user}])
        return r["message"]["content"].strip()
    raise ValueError(f"unknown llm backend: {backend}")


def advise(diag, *, cfg=None, backend=None, n_results=None) -> dict:
    """Return grounded advice for a diagnosis. diag is a dict (or a Diagnosis;
    pass it through diagnosis_from_physics first for best results)."""
    cfg = cfg or load_config()
    backend = backend or cfg["rag"]["llm_backend"]
    query = build_query(diag if isinstance(diag, dict) else diagnosis_from_physics(diag))
    diagd = diag if isinstance(diag, dict) else diagnosis_from_physics(diag)
    retrieved = retrieve(query, cfg=cfg, n_results=n_results)

    used = backend
    if backend == "template":
        advice = _generate_template(diagd, retrieved)
    else:
        try:
            advice = _generate_llm(diagd, retrieved, cfg, backend)
        except Exception as e:  # noqa: BLE001 - graceful offline fallback
            advice = (_generate_template(diagd, retrieved)
                      + f"\n\n[note: {backend} backend unavailable ({e}); used offline template]")
            used = "template(fallback)"

    citations = sorted({r["source"] for r in retrieved})
    return {"advice": _ascii(advice), "citations": citations, "query": query,
            "retrieved": retrieved, "backend": used}


# --- free-form Q&A (the chatbot) ----------------------------------------------
# Same retrieval + grounding + citation discipline as advise(), but driven by a
# user QUESTION (and optional conversation history) instead of a diagnosis. Used
# by POST /api/chat. Physics/knowledge is ground truth: answer ONLY from retrieved
# context, cite sources, and say so when the context does not cover the question.

def _format_context_block(ctx) -> str:
    """Render the operator's current reading into a compact, readable block so the
    LLM (or the offline template) can answer specifically about it."""
    if not ctx or not isinstance(ctx, dict):
        return ""
    lines = ["CURRENT READING (the operator's latest diagnosis on the bench):"]
    if ctx.get("file"):
        lines.append(f"  file={ctx['file']}")
    base = _format_numbers(ctx)
    if base:
        lines.append("  " + base)
    if ctx.get("bearing"):
        lines.append(f"  bearing={ctx['bearing']}")
    matched = [m for m in (ctx.get("matched") or []) if isinstance(m, dict)]
    hzs = [f"{m.get('label')} ~ {float(m.get('hz')):.1f} Hz"
           for m in matched[:6] if m.get("hz") is not None]
    if hzs:
        lines.append("  matched fault frequencies: " + ", ".join(hzs))
    mod = ctx.get("modulation")
    if isinstance(mod, dict) and mod.get("family"):
        dp = mod.get("depth_pct")
        lines.append(f"  {mod['family']} envelope modulation depth"
                     + (f" = {float(dp):.1f}%" if isinstance(dp, (int, float)) else ""))
    mdl = ctx.get("model")
    if isinstance(mdl, dict) and mdl.get("predicted"):
        conf = mdl.get("confidence")
        confs = f" at {float(conf) * 100:.0f}% confidence" if isinstance(conf, (int, float)) else ""
        agree = ("model and physics AGREE" if mdl.get("agree")
                 else "model and physics DISAGREE (physics wins)")
        lines.append(f"  model predicted {mdl['predicted']}{confs}; {agree}")
    return "\n".join(lines)


def _generate_llm_answer(question, history, retrieved, cfg, backend, context=None) -> str:
    """Conversational, context-grounded answer. Raises on failure so answer()
    can fall back to the retrieval-only template."""
    kb = "\n\n".join(f"[{r['source']}] {r['text']}" for r in retrieved)
    reading = _format_context_block(context)
    sys_prompt = (
        "You are the PRISM advisor, a rotating-machinery vibration expert for the ZHT1 "
        "rotor test bench. The guiding rule of this system is: physics is ground truth, "
        "the model only confirms. Answer the user's question using ONLY the provided "
        "knowledge context (and the CURRENT READING numbers when given). Cite knowledge "
        "sources in square brackets like [file]. When a CURRENT READING is provided, "
        "answer specifically about it and refer to its actual numbers. If the context "
        "does not contain the answer, say so plainly and suggest what to check -- never "
        "invent numbers or facts. Be concise, technical, and practical. ASCII only.")
    msgs = [{"role": "system", "content": sys_prompt}]
    for h in (history or [])[-8:]:
        role = h.get("role") if isinstance(h, dict) else None
        content = h.get("content") if isinstance(h, dict) else None
        if role in ("user", "assistant") and content:
            msgs.append({"role": role, "content": str(content)[:2000]})
    user = ((reading + "\n\n") if reading else "") + \
        f"Knowledge context:\n{kb}\n\nQuestion: {question}"
    msgs.append({"role": "user", "content": user})
    model = cfg["rag"]["llm_model"]
    key = os.environ.get(cfg["rag"]["api_key_env"], "")
    if backend == "groq":
        import groq
        if not key:
            raise RuntimeError(f"{cfg['rag']['api_key_env']} not set")
        client = groq.Groq(api_key=key)
        r = client.chat.completions.create(model=model, messages=msgs,
                                           temperature=0.2, max_tokens=600)
        return r.choices[0].message.content.strip()
    if backend == "anthropic":
        import anthropic
        if not key:
            raise RuntimeError(f"{cfg['rag']['api_key_env']} not set")
        client = anthropic.Anthropic(api_key=key)
        amsgs = [m for m in msgs if m["role"] != "system"]
        r = client.messages.create(model=model, max_tokens=600, system=sys_prompt,
                                    messages=amsgs)
        return r.content[0].text.strip()
    if backend == "ollama":
        import ollama
        r = ollama.chat(model=model, messages=msgs)
        return r["message"]["content"].strip()
    raise ValueError(f"unknown llm backend: {backend}")


def _answer_template(question, retrieved, context=None) -> str:
    """Offline fallback: surface the operator's reading + the most relevant
    indexed knowledge verbatim."""
    lines = ["QUESTION: " + _ascii(question), ""]
    reading = _format_context_block(context)
    if reading:
        lines.append(_ascii(reading))
        lines.append("")
    lines.append("No live language model is configured, but here is the most relevant "
                 "indexed knowledge for your question:")
    for r in retrieved:
        lines.append(f"  - {_snippet(r['text'], 280)}  [{r['source']}]")
    lines.append("")
    lines.append("(Set rag.llm_backend=groq with GROQ_API_KEY for conversational answers.)")
    return "\n".join(lines)


def answer(question, *, history=None, context=None, cfg=None, backend=None,
           n_results=None) -> dict:
    """Answer a free-form question, grounded in the indexed knowledge base and
    citing its sources. history is an optional list of {role, content} turns;
    context is an optional dict describing the operator's current reading (verdict,
    matched fault frequencies, ISO zone, model call) -> answers get reading-specific."""
    cfg = cfg or load_config()
    backend = backend or cfg["rag"]["llm_backend"]
    q = (question or "").strip()
    rq = q or "bearing vibration"
    if context:
        try:  # enrich retrieval with the reading's verdict/fault families
            extra = build_query(context)
            if extra:
                rq = (q + " ; " + extra).strip(" ;") or extra
        except Exception:  # noqa: BLE001 - context is best-effort enrichment
            pass
    retrieved = retrieve(rq, cfg=cfg, n_results=n_results)
    used = backend
    if backend == "template":
        text = _answer_template(q, retrieved, context)
    else:
        try:
            text = _generate_llm_answer(q, history, retrieved, cfg, backend, context)
        except Exception as e:  # noqa: BLE001 - graceful offline fallback
            text = (_answer_template(q, retrieved, context)
                    + f"\n\n[note: {backend} backend unavailable ({e}); used offline retrieval]")
            used = "template(fallback)"
    citations = sorted({r["source"] for r in retrieved})
    return {"answer": _ascii(text), "citations": citations, "query": q,
            "retrieved": retrieved, "backend": used}


if __name__ == "__main__":
    demo = {"verdict": "outer_race", "severity": "warning", "health_index": 55,
            "shaft_rpm": 2002, "iso_zone": "C",
            "matched": [{"label": "BPFO x1", "hz": 107.3},
                        {"label": "BPFO x2", "hz": 214.6}]}
    rep = advise(demo)
    print(f"[advisor] backend={rep['backend']}  query={rep['query']!r}")
    print(f"[advisor] citations: {rep['citations']}\n")
    print(rep["advice"])
