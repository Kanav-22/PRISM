"""
verify_phase7.py - Phase 7 acceptance check (web app; re-platform W5 cutover).

Run from the repo root:
    python -m tests.verify_phase7

The zero-build static site in website/ is THE product at / since the W5 cutover
(config api.serve_website_at_root: true). The React console (app/console/dist) is
ARCHIVED - no longer served. This gate asserts the cutover held and the API
contract the site depends on is intact.

Checks (FastAPI TestClient; offline - forces the template advisor for determinism):
  1. website/ exists and is served at /: GET / is the static site (its nav links to
     dashboard.html / workbench.html) and NOT the old console (no data-app=prism-console).
  2. The site's pages + static assets load: dashboard/history/workbench/advisor .html,
     js/lib/{api,ws,adapt}.js, styles/tokens.css (200); /app alias serves the site.
  3. POST /api/diagnose returns the web report contract (verdict/severity/health +
     chart arrays incl. severity_detail + cited advice).
  4. The diagnosis is PERSISTED -> GET /diagnoses/{id}/report (history drill-down).
  5. GET /api/bench returns the dashboard schematic shape (config-driven).
  6. POST /api/explain returns model-vs-physics agreement + XAI.
  7. POST /api/chat returns a grounded, cited advisor answer (the RAG chatbot;
     offline template-fallback here since GROQ_API_KEY is popped for determinism).

ASCII-only output.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app, _WEBSITE
from storage.store import SQLiteStore
from tests.test_api import _synth_oros


def main() -> int:
    print("=" * 70)
    print("PRISM_BEST  ::  Phase 7 verification (web app; re-platform W5 cutover)")
    print("=" * 70)

    # 0. the static site must exist - fail LOUD and actionable if not.
    idx = _WEBSITE / "index.html"
    if not idx.exists():
        print("\n[FAIL] static site missing:", idx)
        print("       the product frontend is the zero-build site in website/.")
        print("\nPHASE 7 RESULT: FAIL")
        return 1

    saved = os.environ.pop("GROQ_API_KEY", None)   # offline/deterministic advisor
    app.state.store = SQLiteStore(":memory:")
    client = TestClient(app)

    # 1. static site served at / (cutover), NOT the console
    root = client.get("/")
    txt = root.text
    is_site = ("dashboard.html" in txt and "workbench.html" in txt)
    console_gone = 'data-app="prism-console"' not in txt
    c_root = root.status_code == 200 and is_site and console_gone
    print(f"\n[1] site at /: status={root.status_code} "
          f"site_nav={'yes' if is_site else 'NO'} console_archived={'yes' if console_gone else 'NO'}")

    # 2. pages + static assets load + /app alias
    pages = ["/dashboard.html", "/history.html", "/workbench.html", "/advisor.html",
             "/js/lib/api.js", "/js/lib/ws.js", "/js/lib/adapt.js", "/styles/tokens.css"]
    codes = {p: client.get(p).status_code for p in pages}
    app_code = client.get("/app/").status_code
    c_pages = all(c == 200 for c in codes.values())
    c_app = app_code == 200
    print("\n[2] pages + assets:")
    for p, c in codes.items():
        print(f"    {c}  {p}")
    print(f"    {app_code}  /app/ (alias)")

    # 3. /api/diagnose contract (incl. chart arrays + severity_detail)
    tmp = Path(tempfile.mkdtemp()) / "synth.txt"
    _synth_oros(tmp)
    with open(tmp, "rb") as f:
        r = client.post("/api/diagnose",
                        files={"file": ("synth_1500rpm.txt", f, "text/plain")})
    body = r.json() if r.status_code == 200 else {}
    ch = body.get("charts", {})
    c_report = (r.status_code == 200 and "verdict" in body and "severity" in body
                and "health_index" in body)
    c_charts = (bool(ch.get("spectrum", {}).get("freqs_hz"))
                and bool(ch.get("envelope", {}).get("freqs_hz"))
                and "fault_lines" in ch.get("envelope", {}))
    c_sev = "severity_detail" in body
    c_advice = bool(body.get("advice", {}).get("citations"))
    print(f"\n[3] /api/diagnose: status={r.status_code} verdict={body.get('verdict')} "
          f"severity={body.get('severity')}")
    print(f"    charts: spectrum={len(ch.get('spectrum',{}).get('freqs_hz',[]))}pts "
          f"envelope={len(ch.get('envelope',{}).get('freqs_hz',[]))}pts "
          f"spectrogram={'yes' if ch.get('spectrogram') else 'no'} "
          f"severity_detail={'yes' if c_sev else 'no'}")

    # 4. persistence -> history drill-down report
    did = body.get("diagnosis_id")
    rep = client.get(f"/diagnoses/{did}/report") if did is not None else None
    rb = rep.json() if (rep is not None and rep.status_code == 200) else {}
    c_persist = bool(rb.get("available")) and bool(rb.get("report"))
    print(f"\n[4] persistence: diagnosis_id={did} report_available={rb.get('available')}")

    # 5. /api/bench shape (dashboard schematic)
    bench = client.get("/api/bench")
    bb = bench.json() if bench.status_code == 200 else {}
    c_bench = (bench.status_code == 200 and "rig" in bb and "channels" in bb
               and "bearing" in bb and "classes" in bb
               and "names" in bb.get("classes", {}))
    print(f"\n[5] /api/bench: status={bench.status_code} rig={bb.get('rig')} "
          f"channels={len(bb.get('channels', []))}")

    # 6. /api/explain (model vs physics + XAI)
    with open(tmp, "rb") as f:
        rx = client.post("/api/explain",
                         files={"file": ("synth_1500rpm.txt", f, "text/plain")})
    xb = rx.json() if rx.status_code == 200 else {}
    c_explain = (rx.status_code == 200 and "predicted" in xb and "agree" in xb
                 and "model_top_freqs" in xb and "counterfactual" in xb)
    print(f"\n[6] /api/explain: status={rx.status_code} predicted={xb.get('predicted')} "
          f"agree={xb.get('agree')} physics={xb.get('physics_family')}")

    # 7. /api/chat (RAG advisor chatbot) - grounded answer + cited sources
    rc = client.post("/api/chat", json={"question": "What is BPFO?", "history": []})
    cb = rc.json() if rc.status_code == 200 else {}
    c_chat = (rc.status_code == 200 and bool(cb.get("answer"))
              and bool(cb.get("citations")))
    print(f"\n[7] /api/chat: status={rc.status_code} backend={cb.get('backend')} "
          f"citations={len(cb.get('citations', []))}")

    app.state.store.close()
    app.state.store = None
    if saved is not None:
        os.environ["GROQ_API_KEY"] = saved

    print("\n--- PHASE 7 CRITERIA ---")
    print(f"  [{'PASS' if c_root else 'FAIL'}] static site served at / (cutover; console archived)")
    print(f"  [{'PASS' if c_pages else 'FAIL'}] site pages + JS/CSS assets load")
    print(f"  [{'PASS' if c_app else 'FAIL'}] /app alias serves the site")
    print(f"  [{'PASS' if c_report else 'FAIL'}] /api/diagnose returns the report contract")
    print(f"  [{'PASS' if c_charts else 'FAIL'}] report includes chart arrays + fault lines")
    print(f"  [{'PASS' if c_sev else 'FAIL'}] report includes severity_detail")
    print(f"  [{'PASS' if c_advice else 'FAIL'}] report includes cited advice")
    print(f"  [{'PASS' if c_persist else 'FAIL'}] diagnosis persisted -> drill-down report")
    print(f"  [{'PASS' if c_bench else 'FAIL'}] /api/bench returns the schematic shape")
    print(f"  [{'PASS' if c_explain else 'FAIL'}] /api/explain returns model-vs-physics + XAI")
    print(f"  [{'PASS' if c_chat else 'FAIL'}] /api/chat returns a grounded, cited advisor answer")

    passed = (c_root and c_pages and c_app and c_report and c_charts and c_sev
              and c_advice and c_persist and c_bench and c_explain and c_chat)
    print("\n" + "=" * 70)
    print("PHASE 7 RESULT:", "PASS" if passed else "FAIL")
    print("=" * 70)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
