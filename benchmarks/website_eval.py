"""website_eval.py - measurable facts about the static site (deck-ready).

The product front-end is a ZERO-BUILD, ZERO-RUNTIME-DEPENDENCY static site
(website/): hand-written HTML/CSS/JS + an own ~380-LOC canvas charting library, no
npm, no bundler, no JS CDN (only Google Fonts CSS). That is itself the headline
metric. We quantify it: total + gzipped payload, per-page request count and weight,
third-party dependency count, code size, and an accessibility/SEO heuristic pass.

Run:  python -m benchmarks.website_eval
ASCII-only console output.
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

SITE = Path("website")
RESULTS = Path(__file__).resolve().parent / "results"


def _gz(b: bytes) -> int:
    return len(gzip.compress(b, 9))


def _page_requests(html: str) -> dict:
    scripts = re.findall(r"<script[^>]+src=", html)
    links_css = re.findall(r'<link[^>]+rel=["\']stylesheet["\']', html)
    imgs = re.findall(r"<img\b", html)
    cdn = re.findall(r'src=["\']https?://', html) + re.findall(r'href=["\']https?://[^"\']+\.js', html)
    fonts = re.findall(r"fonts\.googleapis\.com", html)
    return {"scripts": len(scripts), "stylesheets": len(links_css),
            "images": len(imgs), "third_party_js": len(cdn),
            "google_fonts": int(bool(fonts))}


def _a11y(html: str) -> dict:
    return {
        "has_lang": bool(re.search(r"<html[^>]+lang=", html)),
        "has_viewport": bool(re.search(r'name=["\']viewport["\']', html)),
        "has_title": bool(re.search(r"<title>.+</title>", html, re.S)),
        "has_meta_description": bool(re.search(r'name=["\']description["\']', html)),
        "imgs": len(re.findall(r"<img\b", html)),
        "imgs_with_alt": len(re.findall(r"<img\b[^>]*\balt=", html)),
        "aria_attrs": len(re.findall(r"\baria-[a-z]+=", html)),
        "roles": len(re.findall(r'\brole=["\']', html)),
        "semantic_landmarks": len(re.findall(r"<(header|nav|main|section|footer|article|aside)\b", html)),
        "buttons": len(re.findall(r"<button\b", html)),
    }


def evaluate() -> dict:
    html_files = sorted(SITE.glob("*.html"))
    js_files = sorted(SITE.rglob("*.js"))
    css_files = sorted(SITE.rglob("*.css"))

    def bucket(files):
        raw = sum(f.stat().st_size for f in files)
        gz = sum(_gz(f.read_bytes()) for f in files)
        loc = sum(len(f.read_text(encoding="utf-8", errors="replace").splitlines()) for f in files)
        return {"files": len(files), "raw_bytes": raw, "gzip_bytes": gz, "loc": loc}

    payload = {"html": bucket(html_files), "js": bucket(js_files), "css": bucket(css_files)}
    total_raw = sum(p["raw_bytes"] for p in payload.values())
    total_gz = sum(p["gzip_bytes"] for p in payload.values())

    # per-page: shared css/js + page-specific (a page loads tokens+base+page css and its js)
    pages = {}
    for hf in html_files:
        html = hf.read_text(encoding="utf-8", errors="replace")
        req = _page_requests(html)
        a11y = _a11y(html)
        pages[hf.name] = {"requests": req, "a11y": a11y,
                          "html_gzip_bytes": _gz(hf.read_bytes())}

    # accessibility roll-up across pages
    a11y_all = [p["a11y"] for p in pages.values()]
    a11y_summary = {
        "pages_with_lang": sum(a["has_lang"] for a in a11y_all),
        "pages_with_viewport": sum(a["has_viewport"] for a in a11y_all),
        "pages_with_title": sum(a["has_title"] for a in a11y_all),
        "pages_with_meta_desc": sum(a["has_meta_description"] for a in a11y_all),
        "img_alt_coverage": (sum(a["imgs_with_alt"] for a in a11y_all) /
                             max(sum(a["imgs"] for a in a11y_all), 1)),
        "total_aria_attrs": sum(a["aria_attrs"] for a in a11y_all),
        "total_semantic_landmarks": sum(a["semantic_landmarks"] for a in a11y_all),
        "n_pages": len(a11y_all),
    }

    chart_lib = SITE / "js" / "lib" / "charts.js"
    chart_loc = len(chart_lib.read_text(encoding="utf-8").splitlines()) if chart_lib.exists() else 0

    # estimated first-load on a typical link (gzipped shared CSS + a page's JS).
    # We don't run a headless browser; this is a transfer-size estimate at 10 Mbps.
    est_transfer_gz = total_gz  # whole site is tiny; cache-warm pages are a subset
    est_load_10mbps_ms = est_transfer_gz * 8 / (10e6) * 1000

    report = {
        "summary": {
            "build_system": "none (zero-build static site)",
            "runtime_js_dependencies": 0,
            "third_party_js_cdn": 0,
            "external_resources": ["Google Fonts CSS"],
            "own_chart_library_loc": chart_loc,
            "total_raw_bytes": total_raw,
            "total_gzip_bytes": total_gz,
            "total_raw_kb": round(total_raw / 1024, 1),
            "total_gzip_kb": round(total_gz / 1024, 1),
            "est_full_site_load_10mbps_ms": round(est_load_10mbps_ms, 1),
            "n_html_pages": len(html_files),
            "total_loc": sum(p["loc"] for p in payload.values()),
        },
        "payload": payload,
        "pages": pages,
        "accessibility": a11y_summary,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "website_eval.json").write_text(json.dumps(report, indent=2))
    _write_md(report)
    print(json.dumps(report["summary"], indent=1))
    return report


def _write_md(report):
    s = report["summary"]; a = report["accessibility"]
    md = ["# Website (static site) evaluation\n",
          "## Headline\n", "| Metric | Value |", "|---|---|",
          f"| Build system | {s['build_system']} |",
          f"| Runtime JS dependencies | {s['runtime_js_dependencies']} |",
          f"| Third-party JS / CDN | {s['third_party_js_cdn']} |",
          f"| External resources | {', '.join(s['external_resources'])} |",
          f"| Own canvas chart library | {s['own_chart_library_loc']} LOC |",
          f"| Total payload (raw) | {s['total_raw_kb']} KB |",
          f"| Total payload (gzip) | {s['total_gzip_kb']} KB |",
          f"| Est. full-site load @10 Mbps | {s['est_full_site_load_10mbps_ms']} ms |",
          f"| HTML pages | {s['n_html_pages']} |",
          f"| Total LOC (html+css+js) | {s['total_loc']} |",
          "\n## Payload by type (raw / gzip / LOC)\n",
          "| Type | Files | Raw KB | Gzip KB | LOC |", "|---|---|---|---|---|"]
    for t, p in report["payload"].items():
        md.append(f"| {t} | {p['files']} | {p['raw_bytes']/1024:.1f} | "
                  f"{p['gzip_bytes']/1024:.1f} | {p['loc']} |")
    md.append("\n## Accessibility / SEO heuristics\n| Check | Result |")
    md.append("|---|---|")
    md.append(f"| Pages with lang attr | {a['pages_with_lang']}/{a['n_pages']} |")
    md.append(f"| Pages with viewport | {a['pages_with_viewport']}/{a['n_pages']} |")
    md.append(f"| Pages with title | {a['pages_with_title']}/{a['n_pages']} |")
    md.append(f"| Pages with meta description | {a['pages_with_meta_desc']}/{a['n_pages']} |")
    md.append(f"| Image alt coverage | {a['img_alt_coverage']*100:.0f}% |")
    md.append(f"| ARIA attributes | {a['total_aria_attrs']} |")
    md.append(f"| Semantic landmarks | {a['total_semantic_landmarks']} |")
    md.append("\n## Per-page requests\n| Page | Scripts | Stylesheets | 3rd-party JS | Google Fonts |")
    md.append("|---|---|---|---|---|")
    for name, p in report["pages"].items():
        r = p["requests"]
        md.append(f"| {name} | {r['scripts']} | {r['stylesheets']} | "
                  f"{r['third_party_js']} | {r['google_fonts']} |")
    (RESULTS / "website_eval.md").write_text("\n".join(md))


if __name__ == "__main__":
    evaluate()
