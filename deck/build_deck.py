# -*- coding: utf-8 -*-
"""
Build the PRISM_BEST capstone presentation (17 slides, 16:9, light/projector-safe).
Real numbers only (config.yaml + verified benchmark charts). Tasteful fade animations.
Run:  python deck/build_deck.py
"""
import os
import math
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from PIL import Image
from copy import deepcopy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A    = os.path.join(ROOT, "deck", "assets")
CH   = os.path.join(ROOT, "benchmarks", "results", "charts")

# ---------------------------------------------------------------- palette (light)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BG    = RGBColor(0xFB, 0xFC, 0xFE)
INK   = RGBColor(0x15, 0x20, 0x2E)   # headings
BODY  = RGBColor(0x33, 0x41, 0x4F)   # body text
MUTED = RGBColor(0x6B, 0x77, 0x85)
PANEL = RGBColor(0xF2, 0xF5, 0xF9)
PBORD = RGBColor(0xD7, 0xDF, 0xEA)
BRAND = RGBColor(0x0F, 0x3D, 0x66)   # deep blue brand
TEAL  = RGBColor(0x0E, 0x7C, 0x86)   # gradient partner
PHYS  = RGBColor(0x0E, 0x9F, 0x6E)   # emerald
MODEL = RGBColor(0x25, 0x63, 0xEB)   # blue
DSP   = RGBColor(0xD9, 0x77, 0x06)   # amber
FUSE  = RGBColor(0x7C, 0x3A, 0xED)   # purple
GOOD  = RGBColor(0x16, 0x9E, 0x5B)

HEAD = "Segoe UI Semibold"
FONT = "Segoe UI"
MONO = "Consolas"

EMU_IN = 914400
prs = Presentation()
prs.slide_width  = Inches(13.333)
prs.slide_height = Inches(7.5)
SW, SH = 13.333, 7.5
BLANK = prs.slide_layouts[6]

_page = {"n": 0}

# ---------------------------------------------------------------- low-level helpers
def _solid(shape, color):
    shape.fill.solid(); shape.fill.fore_color.rgb = color

def _noline(shape):
    shape.line.fill.background()

def _line(shape, color, w=1.0):
    shape.line.color.rgb = color; shape.line.width = Pt(w)

def _shadow_off(shape):
    try: shape.shadow.inherit = False
    except Exception: pass

def tint(c, t):
    """Mix colour c toward white by fraction t (0..1)."""
    h = str(c)
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return RGBColor(int(r+(255-r)*t), int(g+(255-g)*t), int(b+(255-b)*t))

def grad_rect(slide, l, t, w, h, c1, c2, angle=0, shape=MSO_SHAPE.RECTANGLE, radius=None):
    sp = slide.shapes.add_shape(shape, Inches(l), Inches(t), Inches(w), Inches(h))
    _shadow_off(sp); _noline(sp)
    try:
        sp.fill.gradient()
        stops = sp.fill.gradient_stops
        stops[0].color.rgb = c1; stops[1].color.rgb = c2
        sp.fill.gradient_angle = angle
    except Exception:
        sp.fill.solid(); sp.fill.fore_color.rgb = c1
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        try: sp.adjustments[0] = radius
        except Exception: pass
    return sp

def waveform(slide, l, t, w, h, color, weight=1.4, cycles=3.0, n=140, env=False):
    """A vibration-signal motif drawn as a freeform poly-line."""
    pts = []
    for i in range(n+1):
        fx = i/n
        amp = h/2.0
        if env:
            amp *= (0.28 + 0.72*math.sin(fx*math.pi))
        y = t + h/2.0 - amp*math.sin(fx*cycles*2*math.pi)
        x = l + fx*w
        pts.append((int(Inches(x)), int(Inches(y))))
    fb = slide.shapes.build_freeform(pts[0][0], pts[0][1], scale=1.0)
    fb.add_line_segments(pts[1:], close=False)
    sp = fb.convert_to_shape()
    sp.fill.background(); sp.line.color.rgb = color; sp.line.width = Pt(weight)
    _shadow_off(sp)
    return sp

def bearing(slide, cx, cy, R, color):
    """A stylised rolling-element bearing cross-section (concentric races + balls)."""
    lw = 2.5
    rect(slide, cx-R, cy-R, 2*R, 2*R, line=color, lw=lw, shape=MSO_SHAPE.OVAL)
    r2 = R*0.50
    rect(slide, cx-r2, cy-r2, 2*r2, 2*r2, line=color, lw=lw, shape=MSO_SHAPE.OVAL)
    r3 = R*0.22
    rect(slide, cx-r3, cy-r3, 2*r3, 2*r3, fill=color, shape=MSO_SHAPE.OVAL)
    nb = 9; rr = (R+r2)/2.0; br = R*0.12
    for k in range(nb):
        a = 2*math.pi*k/nb
        bx = cx + rr*math.cos(a); by = cy + rr*math.sin(a)
        rect(slide, bx-br, by-br, 2*br, 2*br, fill=color, shape=MSO_SHAPE.OVAL)

def rect(slide, l, t, w, h, fill=None, line=None, lw=1.0, shape=MSO_SHAPE.RECTANGLE, radius=None):
    sp = slide.shapes.add_shape(shape, Inches(l), Inches(t), Inches(w), Inches(h))
    _shadow_off(sp)
    if fill is None: sp.fill.background()
    else: _solid(sp, fill)
    if line is None: _noline(sp)
    else: _line(sp, line, lw)
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        try: sp.adjustments[0] = radius
        except Exception: pass
    sp.text_frame.word_wrap = True
    return sp

def textbox(slide, l, t, w, h, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Pt(2)
    tf.margin_top = tf.margin_bottom = Pt(1)
    return tb, tf

def para(tf, text, size=14, color=BODY, bold=False, font=FONT, align=PP_ALIGN.LEFT,
         first=False, space_before=4, space_after=2, bullet=None, level=0, line=1.04):
    p = tf.paragraphs[0] if first and not tf.paragraphs[0].runs else tf.add_paragraph()
    p.alignment = align; p.level = level
    p.space_before = Pt(space_before); p.space_after = Pt(space_after)
    try: p.line_spacing = line
    except Exception: pass
    segs = text if isinstance(text, list) else [(text, {})]
    if bullet:
        r = p.add_run(); r.text = bullet + "  "
        r.font.name = font; r.font.size = Pt(size); r.font.bold = True
        r.font.color.rgb = color if not isinstance(color, tuple) else BODY
    for seg, ov in segs:
        r = p.add_run(); r.text = seg
        r.font.name = ov.get("font", font); r.font.size = Pt(ov.get("size", size))
        r.font.bold = ov.get("bold", bold)
        r.font.color.rgb = ov.get("color", color)
    return p

def fit_box(path, l, t, w, h):
    iw, ih = Image.open(path).size
    ar = iw / ih; bar = w / h
    if ar > bar:
        nw = w; nh = w / ar; nl = l; nt = t + (h - nh) / 2
    else:
        nh = h; nw = h * ar; nt = t; nl = l + (w - nw) / 2
    return nl, nt, nw, nh

def image(slide, path, l, t, w, h, frame=True):
    nl, nt, nw, nh = fit_box(path, l, t, w, h)
    if frame:
        bd = rect(slide, nl-0.04, nt-0.04, nw+0.08, nh+0.08, fill=WHITE, line=PBORD, lw=1.0,
                  shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.03)
    pic = slide.shapes.add_picture(path, Inches(nl), Inches(nt), Inches(nw), Inches(nh))
    return pic

# ---------------------------------------------------------------- slide chrome
def new_slide(title, kicker=None, kcolor=BRAND, page=True):
    s = prs.slides.add_slide(BLANK)
    rect(s, 0, 0, SW, SH, fill=BG)                              # background
    grad_rect(s, 0, 0, SW, 0.16, BRAND, TEAL, angle=0)          # gradient top band
    waveform(s, 10.55, 0.30, 2.25, 0.46, tint(kcolor, 0.55),    # corner vibration motif
             weight=1.2, cycles=3.2, env=True)
    if title is not None:
        kt = 0.46
        if kicker:
            pw = 0.34 + 0.082*len(kicker)
            pill = rect(s, 0.62, 0.34, pw, 0.34, fill=tint(kcolor, 0.85),
                        shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.5)
            pill.text_frame.word_wrap = False
            pill.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            para(pill.text_frame, kicker.upper(), size=10, color=kcolor, bold=True, font=HEAD,
                 align=PP_ALIGN.CENTER, first=True, space_before=0, space_after=0)
            kt = 0.80
        _, tf = textbox(s, 0.60, kt, 12.1, 0.9)
        para(tf, title, size=27, color=INK, bold=True, font=HEAD, first=True,
             space_before=0, space_after=0)
        grad_rect(s, 0.62, kt + 0.86, 1.20, 0.05, kcolor, tint(kcolor, 0.45),
                  shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.5)   # gradient underline
    if page:
        _page["n"] += 1
        rect(s, 0, SH-0.40, SW, 0.012, fill=PBORD)
        _, ff = textbox(s, 0.60, SH-0.40, 8, 0.32, anchor=MSO_ANCHOR.MIDDLE)
        para(ff, "PRISM_BEST  -  Bajaj BEST Capstone 2026  -  TIET Patiala", size=9,
             color=MUTED, first=True, space_before=0, space_after=0)
        _, pf = textbox(s, SW-1.4, SH-0.40, 0.8, 0.32, anchor=MSO_ANCHOR.MIDDLE)
        para(pf, str(_page["n"]), size=10, color=MUTED, bold=True, align=PP_ALIGN.RIGHT,
             first=True, space_before=0, space_after=0)
    return s

def panel(slide, l, t, w, h, fill=PANEL, accent=None):
    pf = fill
    if accent is not None and fill is PANEL:
        pf = tint(accent, 0.90)                       # subtle accent-tinted card
    p = rect(slide, l, t, w, h, fill=pf, line=tint(accent, 0.62) if accent else PBORD, lw=1.0,
             shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.045)
    if accent:
        rect(slide, l, t, 0.07, h, fill=accent, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.5)
    return p

def chip(slide, l, t, text, color, w=None):
    w = w or (0.22 + 0.092*len(text))
    c = rect(slide, l, t, w, 0.34, fill=color, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.5)
    c.text_frame.word_wrap = False
    para(c.text_frame, text, size=10.5, color=WHITE, bold=True, font=HEAD,
         align=PP_ALIGN.CENTER, first=True, space_before=0, space_after=0)
    c.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    return c, w

def diagram_box(slide, l, t, w, h, title, sub=None, color=BRAND, fill=None, tsize=12):
    fill = fill or PANEL
    b = rect(slide, l, t, w, h, fill=fill, line=color, lw=1.5,
             shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.10)
    tf = b.text_frame; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Pt(4); tf.margin_top = tf.margin_bottom = Pt(2)
    para(tf, title, size=tsize, color=INK, bold=True, font=HEAD, align=PP_ALIGN.CENTER,
         first=True, space_before=0, space_after=0, line=1.0)
    if sub:
        for j, ln in enumerate(sub.split("\n")):
            para(tf, ln, size=8.5, color=MUTED, align=PP_ALIGN.CENTER,
                 space_before=1 if j == 0 else 0, space_after=0, line=0.95)
    return b

def arrow(slide, l, t, w, h=0.3, color=MUTED, shape=MSO_SHAPE.RIGHT_ARROW):
    a = rect(slide, l, t, w, h, fill=color, shape=shape)
    return a

# ---------------------------------------------------------------- ANIMATION (fade cascade)
NSP = "http://schemas.openxmlformats.org/presentationml/2006/main"
def _el(tag, **attrs):
    from lxml import etree
    e = etree.SubElement
    return tag, attrs

def animate(slide, shapes, step=350, dur=420, first_delay=120):
    """Auto-playing entrance-fade cascade (After Previous) over the given shapes."""
    if not shapes: return
    ids = [sp.shape_id for sp in shapes]
    blocks = []
    cid = 100  # local counter; uniqueness within slide timing
    eff = []
    for i, sid in enumerate(ids):
        c1, c2 = cid+1, cid+2
        delay = first_delay if i == 0 else step
        eff.append(f'''
        <p:par>
          <p:cTn id="{cid}" presetID="10" presetClass="entr" presetSubtype="0" fill="hold" grpId="0" nodeType="afterEffect">
            <p:stCondLst><p:cond delay="{delay}"/></p:stCondLst>
            <p:childTnLst>
              <p:set>
                <p:cBhvr>
                  <p:cTn id="{c1}" dur="1" fill="hold"/>
                  <p:tgtEl><p:spTgt spid="{sid}"/></p:tgtEl>
                  <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
                </p:cBhvr>
                <p:to><p:strVal val="visible"/></p:to>
              </p:set>
              <p:animEffect transition="in" filter="fade">
                <p:cBhvr>
                  <p:cTn id="{c2}" dur="{dur}"/>
                  <p:tgtEl><p:spTgt spid="{sid}"/></p:tgtEl>
                </p:cBhvr>
              </p:animEffect>
            </p:childTnLst>
          </p:cTn>
        </p:par>''')
        cid += 3
    xml = f'''<p:timing xmlns:p="{NSP}">
      <p:tnLst>
        <p:par>
          <p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot">
            <p:childTnLst>
              <p:seq concurrent="1" nextAc="seek">
                <p:cTn id="2" dur="indefinite" nodeType="mainSeq">
                  <p:childTnLst>
                    <p:par>
                      <p:cTn id="3" fill="hold">
                        <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                        <p:childTnLst>{''.join(eff)}
                        </p:childTnLst>
                      </p:cTn>
                    </p:par>
                  </p:childTnLst>
                </p:cTn>
                <p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>
                <p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst>
              </p:seq>
            </p:childTnLst>
          </p:cTn>
        </p:par>
      </p:tnLst>
    </p:timing>'''
    from lxml import etree
    timing = etree.fromstring(xml)
    # remove any existing timing then append
    for old in slide._element.findall(qn('p:timing')):
        slide._element.remove(old)
    slide._element.append(timing)

# ================================================================ SLIDES
def auto(slide, exclude=0):
    """Animate all real content shapes on the slide (skip bg + top band)."""
    shps = [sp for sp in slide.shapes]
    # skip first two (bg rect, top band); keep the rest in z-order
    content = shps[2:]
    # cap to avoid overly long sequences
    animate(slide, content[:18])

# ---- Slide 1 : Title
def s01():
    s = prs.slides.add_slide(BLANK)
    rect(s, 0, 0, SW, SH, fill=BG)
    grad_rect(s, 0, 0, SW, 2.72, BRAND, TEAL, angle=8)
    rect(s, 0, 2.72, SW, 0.09, fill=PHYS)
    # hero motifs (drawn behind the text)
    waveform(s, 0.0, 1.78, 13.333, 1.05, tint(BRAND, 0.34), weight=1.5, cycles=8, env=True)
    bearing(s, 12.15, 0.86, 0.60, RGBColor(0x9F, 0xD2, 0xDE))
    # brand mark
    _, bf = textbox(s, 0.85, 0.42, 11, 0.5)
    para(bf, "PRISM_BEST", size=15, color=RGBColor(0x9F,0xC6,0xE8), bold=True, font=HEAD, first=True)
    _, tf = textbox(s, 0.85, 0.82, 10.4, 1.6)
    para(tf, "Physics-Informed Bearing & Rotor Health Monitoring", size=31, color=WHITE,
         bold=True, font=HEAD, first=True, space_after=5, line=1.02)
    para(tf, "Three co-equal experts - physics, transformer & DSP - weighted by a condition-aware gate.",
         size=14, color=RGBColor(0xCF,0xE2,0xF2), bold=True, line=1.06)
    _, sf = textbox(s, 0.85, 2.92, 11.6, 0.6)
    para(sf, [("Each recording is scored independently, then ", {"color": BODY}),
              ("weighted - no single channel can overrule the others", {"color": INK, "bold": True}),
              (". Disagreement is always surfaced, never hidden.", {"color": BODY})],
         size=13, first=True, line=1.1)
    # info panels
    y = 3.75
    cols = [("RIG", "ZHT1 rotor test bench", "Bearing + shaft + rotor disc (no gearbox);\nOROS DAQ, NVGate export"),
            ("PROGRAM", "Bajaj BEST Capstone 2026", "TIET Patiala  x  Bajaj Auto Ltd.\nVertical-2  -  AI / ML"),
            ("STACK", "Python - PyTorch - FastAPI", "Physics engine + transformer + RAG\n+ zero-build static website")]
    cw = 3.78; gap = 0.30; x = 0.85
    for k, t, d in cols:
        panel(s, x, y, cw, 1.55, accent=MODEL)
        _, pf = textbox(s, x+0.22, y+0.16, cw-0.4, 1.3)
        para(pf, k, size=10.5, color=MODEL, bold=True, font=HEAD, first=True, space_after=2)
        para(pf, t, size=13.5, color=INK, bold=True, font=HEAD, space_after=3, line=1.0)
        for ln in d.split("\n"):
            para(pf, ln, size=10.5, color=MUTED, space_before=0, space_after=0, line=1.0)
        x += cw + gap
    # team / mentor placeholders
    py = 5.55
    panel(s, 0.85, py, 11.63, 1.45, fill=WHITE)
    _, gf = textbox(s, 1.10, py+0.16, 5.4, 1.2)
    para(gf, "TEAM  (Group __)", size=10.5, color=BRAND, bold=True, font=HEAD, first=True, space_after=3)
    for nm in ["[ Student 1  -  Regn. No. __________ ]",
               "[ Student 2  -  Regn. No. __________ ]",
               "[ Student 3  -  Regn. No. __________ ]",
               "[ Student 4  -  Regn. No. __________ ]"]:
        para(gf, nm, size=11, color=BODY, space_before=0, space_after=1, line=1.05)
    _, mf = textbox(s, 6.85, py+0.16, 5.4, 1.2)
    para(mf, "MENTORS", size=10.5, color=BRAND, bold=True, font=HEAD, first=True, space_after=3)
    for nm in ["[ Mentor 1 ]", "[ Mentor 2 ]", "[ Mentor 3 ]", "[ Mentor 4 ]"]:
        para(mf, nm, size=11, color=BODY, space_before=0, space_after=1, line=1.05)
    return s

# ---- Slide 2 : Table of contents
def s02():
    s = new_slide("Table of Contents", kicker="Navigation")
    items = [
        ("01", "Background & Problem", "Why bearing diagnosis is hard - and why V1 (ML-first) failed", PHYS),
        ("02", "Scope & Utility", "Post-run + live monitoring; Expert and Operator views", MODEL),
        ("03", "Objectives", "Eight concrete, measurable engineering goals", DSP),
        ("04", "Literature Survey", "Bearing fault physics + ML / XAI for condition monitoring", FUSE),
        ("05", "Architecture", "End-to-end block diagram: ingest -> 3 experts -> fusion -> web", BRAND),
        ("06", "Techniques & Tools", "FFT, envelope, kurtogram, transformer transfer, SHAP", PHYS),
        ("07", "Results & Snapshots", "Calibration win, cross-condition F1, physics-agreement", MODEL),
        ("08", "Methodology Deep-Dive", "Data pipeline, training, fusion gate, deployment", DSP),
        ("09", "Highlights & Deliverables", "What shipped - ten verified components", FUSE),
        ("10", "Learning & Team Roles", "Professional and technical insights; contributions", BRAND),
    ]
    cw = 5.95; ch = 0.92; gx = 0.55; x0 = 0.60; y0 = 1.85
    for i, (n, t, d, c) in enumerate(items):
        col = i % 2; row = i // 2
        x = x0 + col*(cw+gx); y = y0 + row*(ch+0.13)
        panel(s, x, y, cw, ch, accent=c)
        _, nf = textbox(s, x+0.18, y+0.10, 0.95, 0.72, anchor=MSO_ANCHOR.MIDDLE)
        para(nf, n, size=23, color=c, bold=True, font=HEAD, first=True, space_before=0, space_after=0)
        _, tf = textbox(s, x+1.12, y+0.12, cw-1.3, 0.72, anchor=MSO_ANCHOR.MIDDLE)
        para(tf, t, size=13.5, color=INK, bold=True, font=HEAD, first=True, space_before=0, space_after=1)
        para(tf, d, size=9.5, color=MUTED, space_before=0, space_after=0, line=0.95)
    return s

# ---- Slide 3 : Background & Problem
def s03():
    s = new_slide("Background & Problem Statement", kicker="01  -  Context", kcolor=PHYS)
    # left: narrative
    panel(s, 0.60, 1.75, 6.45, 4.95, accent=PHYS)
    _, tf = textbox(s, 0.90, 1.98, 5.95, 4.5)
    para(tf, "Rolling-element bearings are the #1 failure point of rotating machinery.",
         size=14.5, color=INK, bold=True, font=HEAD, first=True, space_after=8, line=1.05)
    blts = [
        ("The challenge", "Inner-race, outer-race and ball defects each ring at their own theoretical frequency - but those signatures are buried under shaft harmonics and noise."),
        ("Why ZHT1", "A controlled lab rig lets us inject known faults and check the diagnosis against ground truth - the rare case where we can actually verify ourselves."),
        ("The V1 lesson", "V1 was ML-first: it scored near-perfect on a public benchmark yet generalised poorly to the real rig - it had memorised the dataset, not the bearing."),
        ("The V2 answer", "Three independent experts - physics, the transformer and DSP - are weighted per recording by a condition-aware gate. No channel can overrule the others; disagreement is surfaced."),
    ]
    for h, d in blts:
        para(tf, [(h + " - ", {"color": PHYS, "bold": True, "size": 12.5}),
                  (d, {"color": BODY, "size": 11.5})], bullet="-", space_before=6, space_after=0, line=1.06)
    # right: fault-type card
    panel(s, 7.25, 1.75, 5.45, 4.95, fill=WHITE)
    _, rf = textbox(s, 7.55, 1.98, 4.9, 0.5)
    para(rf, "BEARING FAULT FAMILIES", size=11, color=BRAND, bold=True, font=HEAD, first=True)
    faults = [
        ("Outer race", "BPFO", "Defect on the stationary ring; impacts once per ball pass", DSP),
        ("Inner race", "BPFI", "Rotating-ring defect; modulated by shaft speed (sidebands)", MODEL),
        ("Ball / rolling element", "BSF / BDF", "Spins through both races; twice-per-rev impact", PHYS),
        ("Cage / train", "FTF", "Slow sub-synchronous cage looseness", FUSE),
    ]
    yy = 2.5
    for nm, fr, d, c in faults:
        panel(s, 7.55, yy, 4.85, 0.92, accent=c)
        _, ff = textbox(s, 7.78, yy+0.10, 2.7, 0.72, anchor=MSO_ANCHOR.MIDDLE)
        para(ff, nm, size=12.5, color=INK, bold=True, font=HEAD, first=True, space_after=1)
        para(ff, d, size=8.8, color=MUTED, space_before=0, line=0.92)
        chip(s, 10.85, yy+0.28, fr, c)
        yy += 1.02
    return s

# ---- Slide 4 : Scope & Utility
def s04():
    s = new_slide("Scope & Utility", kicker="02  -  What it does", kcolor=MODEL)
    # two delivery modes
    panel(s, 0.60, 1.72, 6.05, 2.05, accent=MODEL)
    _, af = textbox(s, 0.85, 1.90, 5.6, 1.8)
    para(af, "TWO DELIVERY MODES - ONE SHARED ENGINE", size=11, color=MODEL, bold=True, font=HEAD, first=True, space_after=5)
    para(af, [("1)  Post-run upload  ", {"bold":True,"color":INK,"size":12.5}),
              ("- drop an OROS .txt recording, get a structured report.", {"color":BODY,"size":11.5})], space_after=3, line=1.05)
    para(af, [("2)  Live monitor  ", {"bold":True,"color":INK,"size":12.5}),
              ("- stream from the NVGate DAQ; diagnoses pushed over WebSocket.", {"color":BODY,"size":11.5})], line=1.05)
    para(af, "Both paths run the identical physics -> model -> DSP -> fusion pipeline.",
         size=10.5, color=MUTED, space_before=6)
    # two user views
    panel(s, 0.60, 3.92, 6.05, 2.78, accent=PHYS)
    _, uf = textbox(s, 0.85, 4.10, 5.6, 2.5)
    para(uf, "TWO AUDIENCES - TWO VIEWS", size=11, color=PHYS, bold=True, font=HEAD, first=True, space_after=5)
    para(uf, [("Lab technician (Expert view)  ", {"bold":True,"color":INK,"size":12}),
              ("- FFT peaks, fault-frequency comb, ISO thresholds, kurtosis.", {"color":BODY,"size":11})], bullet="-", line=1.05)
    para(uf, [("Plant operator (Operator view)  ", {"bold":True,"color":INK,"size":12}),
              ("- plain-language state + a recommended action.", {"color":BODY,"size":11})], bullet="-", line=1.05, space_before=4)
    para(uf, "UTILITY", size=11, color=PHYS, bold=True, font=HEAD, space_before=10, space_after=3)
    para(uf, "Early fault detection -> less unplanned downtime, lower repair cost, safer operation.",
         size=11.5, color=BODY, line=1.05)
    # right: live product screenshot (dashboard)
    panel(s, 6.85, 1.72, 5.85, 4.98, fill=WHITE)
    _, sf = textbox(s, 7.05, 1.84, 5.5, 0.3)
    para(sf, "LIVE DASHBOARD  -  bench schematic + health trend + WebSocket feed",
         size=9.5, color=MUTED, bold=True, first=True)
    image(s, os.path.join(A, "dash.png"), 7.0, 2.18, 5.55, 4.35, frame=True)
    return s

# ---- Slide 5 : Objectives
def s05():
    s = new_slide("Objectives", kicker="03  -  Eight engineering goals", kcolor=DSP)
    objs = [
        ("Physically correct diagnosis", "Every verdict traced to matched theoretical fault frequencies.", PHYS),
        ("Honest model validation", "Leave-one-speed / load-out cross-condition splits - never a random split.", MODEL),
        ("Genuine XAI", "SHAP + counterfactual + physics-agreement proof, not decoration.", FUSE),
        ("Grounded RAG advisor", "Cites real standards (ISO 20816); machine-specific, not generic.", DSP),
        ("Config-driven architecture", "Rates, geometry, classes, thresholds - one YAML source of truth.", PHYS),
        ("Three co-equal experts", "Physics + model + DSP fused by a gate; disagreement surfaced.", MODEL),
        ("Bespoke professional website", "Zero-build static site - not an AI-generated template.", FUSE),
        ("Digital twin", "Validate and demo the full pipeline without hardware.", DSP),
    ]
    cw = 5.95; ch = 1.10; gx = 0.55; x0 = 0.60; y0 = 1.78
    for i, (t, d, c) in enumerate(objs):
        col = i % 2; row = i // 2
        x = x0 + col*(cw+gx); y = y0 + row*(ch+0.12)
        panel(s, x, y, cw, ch, accent=c)
        num = rect(s, x+0.20, y+0.22, 0.66, 0.66, fill=c, shape=MSO_SHAPE.OVAL)
        num.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        para(num.text_frame, str(i+1), size=18, color=WHITE, bold=True, font=HEAD,
             align=PP_ALIGN.CENTER, first=True, space_before=0, space_after=0)
        _, tf = textbox(s, x+1.05, y+0.16, cw-1.25, ch-0.3, anchor=MSO_ANCHOR.MIDDLE)
        para(tf, t, size=13, color=INK, bold=True, font=HEAD, first=True, space_after=2)
        para(tf, d, size=10.3, color=MUTED, space_before=0, line=0.96)
    return s

# ---- Slide 6 : Literature - physics
def s06():
    s = new_slide("Literature Survey  -  Bearing Fault Physics", kicker="04a  -  Foundations", kcolor=FUSE)
    cards = [
        ("Characteristic frequencies", PHYS,
         ["BPFO / BPFI / BSF / FTF derived from bearing geometry + shaft speed.",
          "Single source of truth: physics/fault_frequencies.py - everything imports it."]),
        ("Envelope demodulation", MODEL,
         ["A defect impact excites a high-frequency resonance, amplitude-modulated at the fault rate.",
          "Hilbert transform recovers the envelope; its FFT exposes the comb."]),
        ("Diagnostic cues", DSP,
         ["Shaft harmonics and sidebands localise inner- vs outer-race faults.",
          "Spectral kurtosis + kurtogram (Antoni 2007) pick the best demodulation band."]),
        ("Severity standard", FUSE,
         ["ISO 20816 velocity-RMS banding (zones A-D) for overall vibration severity.",
          "Band-limited so a single shaft harmonic doesn't dominate the verdict."]),
    ]
    cw = 5.95; ch = 2.18; gx = 0.55; x0 = 0.60; y0 = 1.78
    for i, (t, c, lines) in enumerate(cards):
        col = i % 2; row = i // 2
        x = x0 + col*(cw+gx); y = y0 + row*(ch+0.18)
        panel(s, x, y, cw, ch, accent=c)
        _, tf = textbox(s, x+0.28, y+0.18, cw-0.5, ch-0.35)
        para(tf, t, size=14.5, color=c, bold=True, font=HEAD, first=True, space_after=6)
        for ln in lines:
            para(tf, ln, size=11.5, color=BODY, bullet="-", space_before=4, line=1.06)
    _, src = textbox(s, 0.60, 6.66, 12, 0.3)
    para(src, "Key sources:  ISO 20816  -  SKF bearing handbooks  -  Randall & Antoni, bearing diagnostics  -  Antoni, fast kurtogram (2007)",
         size=9.5, color=MUTED, bold=True, first=True)
    return s

# ---- Slide 7 : Literature - ML/XAI
def s07():
    s = new_slide("Literature Survey  -  ML & Explainability", kicker="04b  -  Modelling", kcolor=FUSE)
    cards = [
        ("Deep models on raw waveforms", MODEL,
         ["No hand-crafted features: the network learns the resonance-to-envelope relationship.",
          "Self-attention relates high-frequency resonances to the modulation envelope globally."]),
        ("Why transformer > CNN / RNN", PHYS,
         ["Global receptive field without feature engineering or recurrence.",
          "Best probability calibration (log-loss) - the key signal the fusion gate consumes."]),
        ("XAI approaches", DSP,
         ["Frequency-band occlusion: mask a band, watch confidence drop.",
          "Kernel SHAP (per-band Shapley) + counterfactual (minimal flip-to-healthy)."]),
        ("Transfer & twin validation", FUSE,
         ["Two-stage transfer: pretrain on large CWRU, fine-tune on the small target rig.",
          "Digital-twin synthetic data validates the pipeline without hardware."]),
    ]
    cw = 5.95; ch = 2.18; gx = 0.55; x0 = 0.60; y0 = 1.78
    for i, (t, c, lines) in enumerate(cards):
        col = i % 2; row = i // 2
        x = x0 + col*(cw+gx); y = y0 + row*(ch+0.18)
        panel(s, x, y, cw, ch, accent=c)
        _, tf = textbox(s, x+0.28, y+0.18, cw-0.5, ch-0.35)
        para(tf, t, size=14.5, color=c, bold=True, font=HEAD, first=True, space_after=6)
        for ln in lines:
            para(tf, ln, size=11.5, color=BODY, bullet="-", space_before=4, line=1.06)
    _, src = textbox(s, 0.60, 6.66, 12, 0.3)
    para(src, "Key sources:  Vaswani et al. (attention)  -  Lundberg & Lee (SHAP)  -  CWRU bearing dataset  -  DFT / cepstrum signal-processing literature",
         size=9.5, color=MUTED, bold=True, first=True)
    return s

# ---- Slide 8 : Architecture block diagram
def s08():
    s = new_slide("System Architecture", kicker="05  -  End-to-end block diagram", kcolor=BRAND)
    # left column: sources -> ingestion (vertically centred on experts)
    diagram_box(s, 0.55, 3.00, 1.55, 1.10, "Sources", "NVGate rig /\ndigital twin", color=MUTED)
    arrow(s, 2.12, 3.42, 0.34, color=MUTED)
    diagram_box(s, 2.50, 3.00, 1.55, 1.10, "Ingestion", "load - resample\n- window", color=BRAND)
    # three experts (stacked)
    ex = [("Physics expert", "FFT - Hilbert\nenvelope match", PHYS, 1.95),
          ("Model expert", "transformer softmax\n+ anomaly / entropy", MODEL, 3.05),
          ("DSP expert", "kurtogram - SK\n- cepstrum", DSP, 4.15)]
    exL, exW = 4.55, 2.75
    for nm, sub, c, y in ex:
        diagram_box(s, exL, y, exW, 1.00, nm, sub, color=c)
        arrow(s, 4.12, y+0.34, 0.36, color=c)        # ingestion -> each expert
    # converge into fusion
    fL = 7.85
    for nm, sub, c, y in ex:
        arrow(s, exL+exW+0.02, y+0.34, 0.40, color=c)
    diagram_box(s, fL, 2.90, 1.85, 1.35, "Fusion gate", "condition-aware\ncombine + dissent",
                color=FUSE, fill=RGBColor(0xF3,0xEE,0xFC))
    arrow(s, fL+1.87, 3.42, 0.34, color=FUSE)
    # delivery (API + website)
    diagram_box(s, 10.10, 2.90, 2.68, 1.35, "FastAPI + Website",
                "/diagnose /explain\n/bench - /ws\nExpert + Operator views", color=MODEL)
    # bottom rail: RAG + storage
    diagram_box(s, fL, 4.55, 1.85, 0.80, "RAG advisor", "cited, grounded", color=DSP, tsize=11)
    arrow(s, fL+1.87, 4.78, 0.34, color=DSP, h=0.26)
    diagram_box(s, 10.10, 4.55, 2.68, 0.80, "Storage", "SQLite / Supabase", color=MUTED, tsize=11)
    # caption + closed loop
    _, cf = textbox(s, 0.55, 5.70, 12.2, 0.95)
    para(cf, "Flow:  OROS .txt  ->  ingestion  ->  three parallel experts  ->  fusion gate  ->  API  ->  website.",
         size=12.5, color=INK, bold=True, font=HEAD, first=True, space_after=3)
    para(cf, [("Weighted fusion:  ", {"color":FUSE,"bold":True,"size":11}),
              ("the three experts are combined per recording by the condition-aware gate - no channel vetoes or outranks the others, and any disagreement is surfaced.",
               {"color":BODY,"size":11})])
    lx = 0.55
    for nm, c in [("Physics", PHYS), ("Model", MODEL), ("DSP", DSP), ("Fusion", FUSE)]:
        _, w = chip(s, lx, 6.72, nm, c); lx += w + 0.22
    return s

# ---- Slide 9 : Techniques & Tools
def s09():
    s = new_slide("Techniques & Tools", kicker="06  -  How it is built", kcolor=PHYS)
    cols = [
        ("PHYSICS / DSP", PHYS, [
            "FFT (scipy.fft) + Hilbert envelope demod",
            "Fast kurtogram for the optimal band",
            "Spectral kurtosis (impulsiveness)",
            "Cepstrum + rahmonic detection",
            "ISO 20816 velocity-RMS severity",
        ]),
        ("MACHINE LEARNING", MODEL, [
            "2-stage transfer: CWRU -> ZHT1",
            "Leave-one-speed-out validation",
            "Transformer encoder + self-attention",
            "3 heads: class + health + anomaly",
            "Loss: class 1.0 / anom 0.3 / health 0.1",
        ]),
        ("XAI", FUSE, [
            "Frequency-band occlusion",
            "Kernel SHAP (per-band Shapley)",
            "Counterfactual: minimal flip-to-healthy",
            "Physics-agreement headline check",
            "Honest AGREE / DISAGREE surfaced",
        ]),
        ("TOOLS & STACK", DSP, [
            "Python 3.12 - PyTorch - NumPy/SciPy",
            "FastAPI (REST + WebSocket)",
            "ChromaDB + MiniLM (RAG)",
            "SQLite + Supabase Postgres",
            "Zero-build static site (HTML/Canvas)",
        ]),
    ]
    cw = 2.99; gx = 0.18; x0 = 0.60; y = 1.80; h = 4.9
    x = x0
    for title, c, items in cols:
        panel(s, x, y, cw, h, fill=WHITE)
        rect(s, x, y, cw, 0.52, fill=c, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.10)
        rect(s, x, y+0.26, cw, 0.26, fill=c)  # square off bottom of header
        _, hf = textbox(s, x+0.1, y+0.04, cw-0.2, 0.44, anchor=MSO_ANCHOR.MIDDLE)
        para(hf, title, size=12, color=WHITE, bold=True, font=HEAD, align=PP_ALIGN.CENTER,
             first=True, space_before=0, space_after=0)
        _, bf = textbox(s, x+0.22, y+0.68, cw-0.4, h-0.85)
        for it in items:
            para(bf, it, size=11, color=BODY, bullet="-", space_before=7, line=1.04)
        x += cw + gx
    return s

# ---- Slide 10 : Results & Snapshots
def s10():
    s = new_slide("Most Relevant Results", kicker="07  -  Proof it works", kcolor=MODEL)
    # left big chart: calibration
    panel(s, 0.60, 1.72, 6.55, 3.55, fill=WHITE)
    image(s, os.path.join(CH, "model_calibration_logloss.png"), 0.72, 1.86, 6.3, 3.05, frame=False)
    _, c1 = textbox(s, 0.72, 4.92, 6.3, 0.32)
    para(c1, "Transformer is the sole calibration leader (log-loss 0.135) - the signal that weights the gate.",
         size=10, color=INK, bold=True, first=True, line=1.0)
    # left lower: fold generalization
    panel(s, 0.60, 5.40, 6.55, 1.80, fill=WHITE)
    image(s, os.path.join(CH, "model_fold_macro_f1.png"), 0.72, 5.50, 4.2, 1.62, frame=False)
    _, c2 = textbox(s, 5.05, 5.55, 2.0, 1.6, anchor=MSO_ANCHOR.MIDDLE)
    para(c2, "Cross-condition", size=11, color=MODEL, bold=True, font=HEAD, first=True, space_after=2)
    para(c2, "Per-fold macro-F1 on held-out loads. Note the honest dip at the toughest fold - no model is uniformly perfect.",
         size=9.3, color=MUTED, line=1.02)
    # right: stat cards
    stats = [
        ("0.945", "CWRU macro-F1", "leave-one-load-out cross-validation (within noise of CNN-1D)", MODEL),
        ("10-fold", "Cross-condition holdouts", "leave-one-speed-out across 300-3000 rpm - honest, not a random split", PHYS),
        ("0.135", "Log-loss", "best-calibrated of 11 models (next best: 0.175)", DSP),
        ("16,384", "Sample window", "~10.7 shaft revolutions at 2000 rpm, 51.2 kHz", FUSE),
    ]
    yy = 1.72
    for v, k, d, c in stats:
        panel(s, 7.35, yy, 5.38, 1.07, accent=c)
        _, vf = textbox(s, 7.58, yy+0.10, 2.0, 0.88, anchor=MSO_ANCHOR.MIDDLE)
        para(vf, v, size=24, color=c, bold=True, font=HEAD, first=True, space_before=0, space_after=0)
        _, kf = textbox(s, 9.55, yy+0.12, 3.05, 0.85, anchor=MSO_ANCHOR.MIDDLE)
        para(kf, k, size=12.5, color=INK, bold=True, font=HEAD, first=True, space_after=1)
        para(kf, d, size=9.3, color=MUTED, space_before=0, line=0.95)
        yy += 1.16
    _, hon = textbox(s, 7.35, yy+0.02, 5.38, 0.55, anchor=MSO_ANCHOR.MIDDLE)
    para(hon, "Honest framing: the transformer is among the top classifiers AND the best-calibrated - it is NOT claimed as a blanket winner.",
         size=9.5, color=BODY, bold=True, first=True, line=1.02)
    return s

# ---- Slide 11 : Data pipeline & labelling
def s11():
    s = new_slide("Methodology  -  Data Pipeline & Labelling", kicker="08a  -  Ground truth", kcolor=PHYS)
    steps = [
        ("Acquire", "OROS .txt from\nNVGate / twin", MUTED),
        ("Ingest", "latin-1, trust rows\nnot header; resample", BRAND),
        ("Physics diagnose", "FFT vs fault-line\nformula (assist)", PHYS),
        ("Hand label", "human approves per\nlabelling_procedure", DSP),
        ("Manifest", "1 row / recording\n-> SQLite + CSV", MODEL),
    ]
    x = 0.60; w = 2.12; y = 1.95
    for i, (t, d, c) in enumerate(steps):
        diagram_box(s, x, y, w, 1.25, t, d, color=c)
        if i < len(steps)-1:
            arrow(s, x+w+0.02, y+0.48, 0.30, color=MUTED)
        x += w + 0.36
    # detail panels
    panel(s, 0.60, 3.65, 6.05, 3.05, accent=PHYS)
    _, lf = textbox(s, 0.85, 3.85, 5.6, 2.7)
    para(lf, "HOW GROUND TRUTH IS ESTABLISHED", size=11, color=PHYS, bold=True, font=HEAD, first=True, space_after=6)
    for h, d in [("Physics assists, human signs off", "physics.diagnose() proposes the fault family from matched frequencies; the engineer confirms by hand against the FFT."),
                 ("One manifest row per recording", "speed, load, bearing serial, health state, replicate - the single registry, trusting actual data rows."),
                 ("Loaders trust the file, not the header", "the header pre-writes an expected point count and is routinely wrong; we count real rows.")]:
        para(lf, [(h+" - ", {"color":INK,"bold":True,"size":11.5}), (d, {"color":BODY,"size":11})],
             bullet="-", space_before=6, line=1.06)
    panel(s, 6.85, 3.65, 5.85, 3.05, fill=WHITE)
    _, df = textbox(s, 7.10, 3.85, 5.4, 2.7)
    para(df, "DATASET  -  ZHT1 2026 CAMPAIGN", size=11, color=MODEL, bold=True, font=HEAD, first=True, space_after=6)
    for h, d in [("Design of experiments", "balanced 4 health states x 2-3 speeds x 2 loads x 3 replicates - enables leave-one-speed / load-out."),
                 ("Speed range", "300 - 3000 rpm under multiple loads, healthy + defective outer-race bearings."),
                 ("Robust ingestion", "polyphase resample to the model rate; ASCII-safe console; reproducible windowing.")]:
        para(df, [(h+" - ", {"color":INK,"bold":True,"size":11.5}), (d, {"color":BODY,"size":11})],
             bullet="-", space_before=6, line=1.06)
    return s

# ---- Slide 12 : Training & validation
def s12():
    s = new_slide("Methodology  -  Training & Validation", kicker="08b  -  Honest metrics", kcolor=MODEL)
    # two-stage flow
    diagram_box(s, 0.60, 1.85, 3.55, 1.15, "Stage 1  -  CWRU pretrain",
                "48 kHz, 4-class, leave-one-load-out\n3-architecture benchmark race", color=MODEL, tsize=12)
    arrow(s, 4.20, 2.30, 0.34, color=MUTED)
    diagram_box(s, 4.70, 1.85, 3.55, 1.15, "Stage 2  -  ZHT1 transfer",
                "fine-tune on physics-labelled rig data\nleave-one-speed-out, frozen arch", color=PHYS, tsize=12)
    arrow(s, 8.30, 2.30, 0.34, color=MUTED)
    diagram_box(s, 8.80, 1.85, 3.90, 1.15, "Frozen + served",
                "transformer powers the model expert\n+ XAI + the gate reliability signal", color=FUSE, tsize=12)
    # why cross-condition
    panel(s, 0.60, 3.30, 6.05, 3.40, accent=DSP)
    _, wf = textbox(s, 0.85, 3.50, 5.6, 3.0)
    para(wf, "WHY CROSS-CONDITION, NOT RANDOM", size=11, color=DSP, bold=True, font=HEAD, first=True, space_after=6)
    para(wf, "A random 80/20 split leaks neighbouring windows of the same recording into both train and test - it reports near-perfect scores and hides real weakness.",
         size=11.5, color=BODY, space_after=5, line=1.06)
    para(wf, "Holding out entire operating conditions (a whole speed or load) is the honest test - the model must generalise, not memorise.",
         size=11.5, color=BODY, space_after=8, line=1.06)
    para(wf, "Reported metrics", size=11, color=DSP, bold=True, font=HEAD, space_after=3)
    para(wf, "accuracy - balanced accuracy - macro-F1 (minority classes) - ROC-AUC - log-loss (calibration)",
         size=11, color=INK, bold=True, line=1.05)
    # right: confusion + hyperparams
    panel(s, 6.85, 3.30, 5.85, 3.40, fill=WHITE)
    _, hf = textbox(s, 7.05, 3.42, 5.5, 0.3)
    para(hf, "CWRU CONFUSION MATRICES  (per architecture)", size=9.5, color=MUTED, bold=True, first=True)
    image(s, os.path.join(CH, "model_confusion_matrices.png"), 7.0, 3.72, 5.55, 1.95, frame=False)
    _, pf = textbox(s, 7.10, 5.78, 5.5, 0.85)
    para(pf, [("Hyper-params:  ", {"color":MODEL,"bold":True,"size":10.5}),
              ("16,384-sample window - 12-head attention - batch 64 - lr 1e-3 pretrain / 1e-4 transfer.",
               {"color":BODY,"size":10.5})], first=True, line=1.05)
    return s

# ---- Slide 13 : Fusion gate
def s13():
    s = new_slide("Methodology  -  Fusion Gate & Experts", kicker="08c  -  The core idea", kcolor=FUSE)
    experts = [
        ("Physics expert", PHYS, "geometry + envelope", "CONFIRMED / UNCONFIRMED fault families + modulation depth - the fault-frequency source of truth."),
        ("Model expert", MODEL, "transformer", "Mean softmax across windows + anomaly + entropy as reliability signals."),
        ("DSP expert", DSP, "signal statistics", "Kurtogram-band comb + spectral kurtosis + cepstral rahmonic - fully independent."),
    ]
    x = 0.60; w = 3.95; y = 1.85
    for nm, c, tag, d in experts:
        panel(s, x, y, w, 2.05, accent=c)
        _, tf = textbox(s, x+0.25, y+0.18, w-0.45, 1.7)
        para(tf, nm, size=14, color=c, bold=True, font=HEAD, first=True, space_after=2)
        para(tf, [("co-equal expert  -  ", {"color":MUTED,"size":9.5}), (tag, {"color":c,"bold":True,"size":10.5})], space_after=5)
        para(tf, d, size=11, color=BODY, line=1.08)
        arrow(s, x+w/2-0.18, y+2.12, 0.36, 0.32, color=c, shape=MSO_SHAPE.DOWN_ARROW)
        x += w + 0.40
    # gate bar
    gate = rect(s, 0.60, 4.40, 12.13, 0.95, fill=RGBColor(0xF3,0xEE,0xFC), line=FUSE, lw=1.5,
                shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12)
    _, gf = textbox(s, 0.80, 4.50, 11.7, 0.75, anchor=MSO_ANCHOR.MIDDLE)
    para(gf, [("CONDITION-AWARE GATE   ", {"color":FUSE,"bold":True,"size":13,"font":HEAD}),
              ("re-weights the three experts per recording from reliability features (speed - shaft confidence - model entropy - spectral-kurtosis peak - ISO zone).  No fixed hierarchy.",
               {"color":BODY,"size":10.5})], first=True, line=1.05)
    # outputs
    panel(s, 0.60, 5.60, 8.4, 1.12, fill=WHITE)
    _, of = textbox(s, 0.85, 5.72, 8.0, 0.9, anchor=MSO_ANCHOR.MIDDLE)
    para(of, [("Output:  ", {"color":INK,"bold":True,"size":12}),
              ("fused verdict + confidence + per-expert weights + ", {"color":BODY,"size":11.5}),
              ("dissent flag", {"color":FUSE,"bold":True,"size":11.5}),
              (".  No expert outranks or vetoes another.", {"color":BODY,"size":11.5})],
         first=True, line=1.06)
    para(of, "Analytic gate ships today (deterministic cold-start); a tiny learned GateNet is scaffolded for ZHT1 fault data.",
         size=10, color=MUTED, space_before=3, line=1.0)
    panel(s, 9.20, 5.60, 3.53, 1.12, accent=FUSE)
    _, hf = textbox(s, 9.42, 5.70, 3.2, 0.95, anchor=MSO_ANCHOR.MIDDLE)
    para(hf, "Disagreement is surfaced,\nnever hidden.", size=12.5, color=FUSE, bold=True, font=HEAD,
         first=True, line=1.05)
    para(hf, "The governing rule of the whole system.", size=9.5, color=MUTED, space_before=2)
    return s

# ---- Slide 14 : Deployment + workbench shot
def s14():
    s = new_slide("Methodology  -  Deployment & Live Operation", kicker="08d  -  Shipping it", kcolor=DSP)
    panel(s, 0.60, 1.75, 6.05, 4.95, accent=DSP)
    _, tf = textbox(s, 0.85, 1.95, 5.6, 4.5)
    para(tf, "RUNTIME", size=11, color=DSP, bold=True, font=HEAD, first=True, space_after=5)
    for h, d in [("Backend", "Python FastAPI on :8000 - serves the API and the static site."),
                 ("Frontend", "Zero-build HTML / CSS / Canvas - no npm in production."),
                 ("Two sources (runtime toggle)", "NVGate hardware export, or the digital twin emitting synthetic OROS on a cadence."),
                 ("Live monitor", "watcher polls the incoming folder every 5 s, diagnoses in a background thread, pushes report + charts to /ws."),
                 ("Persistence", "SQLite locally in the lab; Supabase Postgres when hosted - same Store seam."),
                 ("Deploy target", "Hugging Face Spaces (Docker, CPU torch, RAG built at image time, zero secrets in repo).")]:
        para(tf, [(h+" - ", {"color":INK,"bold":True,"size":11.5}), (d, {"color":BODY,"size":11})],
             bullet="-", space_before=6, line=1.06)
    panel(s, 6.85, 1.75, 5.85, 4.95, fill=WHITE)
    _, sf = textbox(s, 7.05, 1.87, 5.5, 0.3)
    para(sf, "LIVE WORKBENCH  -  model headline + physics proof + severity",
         size=9.5, color=MUTED, bold=True, first=True)
    image(s, os.path.join(A, "workbench.png"), 7.0, 2.18, 5.55, 4.35, frame=True)
    return s

# ---- Slide 15 : Highlights & deliverables
def s15():
    s = new_slide("Key Highlights & Deliverables", kicker="09  -  What shipped", kcolor=FUSE)
    items = [
        ("Physics engine", "fault_frequencies single source; automated peak matching, orbit + ISO.", PHYS),
        ("Transformer model", "CWRU 0.945 F1; cross-condition validated; best-calibrated (log-loss 0.135).", MODEL),
        ("Genuine XAI", "SHAP + counterfactual + physics-agreement proven on real IR/OR cases.", FUSE),
        ("Grounded RAG", "ChromaDB knowledge base; cites ISO 20816 / datasheets, machine-specific.", DSP),
        ("Three-expert fusion", "Physics + model + DSP, condition-aware weighting, dissent surfaced.", FUSE),
        ("Digital twin", "Synthetic signal + OROS writer; full pipeline runs with no hardware.", PHYS),
        ("Professional website", "Zero-build static site, Expert + Operator views, 3 themes, responsive.", MODEL),
        ("Full-stack API", "/diagnose /explain /bench + WebSocket /ws + persistent storage.", DSP),
        ("Config-driven", "One YAML: rates, geometry, classes, thresholds - no magic numbers.", PHYS),
        ("Honest validation", "Cross-condition splits, no leakage, end-to-end verified (187 tests).", MODEL),
    ]
    cw = 5.95; ch = 0.93; gx = 0.55; x0 = 0.60; y0 = 1.78
    for i, (t, d, c) in enumerate(items):
        col = i % 2; row = i // 2
        x = x0 + col*(cw+gx); y = y0 + row*(ch+0.10)
        panel(s, x, y, cw, ch, accent=c)
        ck = rect(s, x+0.20, y+0.255, 0.42, 0.42, fill=c, shape=MSO_SHAPE.OVAL)
        ck.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        para(ck.text_frame, "v", size=14, color=WHITE, bold=True, font=HEAD, align=PP_ALIGN.CENTER,
             first=True, space_before=0, space_after=0)
        _, tf = textbox(s, x+0.80, y+0.13, cw-1.0, ch-0.22, anchor=MSO_ANCHOR.MIDDLE)
        para(tf, t, size=12.5, color=INK, bold=True, font=HEAD, first=True, space_after=1)
        para(tf, d, size=9.6, color=MUTED, space_before=0, line=0.95)
    return s

# ---- Slide 16 : Learning
def s16():
    s = new_slide("Professional & Technical Learning", kicker="10a  -  Insights", kcolor=PHYS)
    items = [
        ("Independent experts", "Three channels derived independently - physics, model, DSP - and weighted by condition beat any single arbiter.", PHYS),
        ("Cross-condition validation", "Random splits on vibration data are deceptive; holding out whole conditions exposed the real generalisation gap.", MODEL),
        ("XAI as proof, not decoration", "SHAP + counterfactual close a loop with physics and build credibility - not post-hoc storytelling.", FUSE),
        ("Calibration > raw accuracy", "Self-attention's global view suits modulation patterns; calibration, not accuracy, is what makes the gate trustworthy.", DSP),
        ("Config-driven design", "One YAML killed scattered magic numbers and let us re-tune rates / geometry without touching code.", PHYS),
        ("Surface disagreement", "Three independent channels that expose dissent beat a single confident black box.", MODEL),
        ("Twin discipline", "Synthetic data is invaluable for demo - but must be hard-gated out of training.", FUSE),
        ("Professional simplicity", "A zero-build static site deploys and scales more easily than a heavy bundled SPA.", DSP),
    ]
    cw = 5.95; ch = 1.10; gx = 0.55; x0 = 0.60; y0 = 1.78
    for i, (t, d, c) in enumerate(items):
        col = i % 2; row = i // 2
        x = x0 + col*(cw+gx); y = y0 + row*(ch+0.12)
        panel(s, x, y, cw, ch, accent=c)
        _, tf = textbox(s, x+0.25, y+0.14, cw-0.45, ch-0.24, anchor=MSO_ANCHOR.MIDDLE)
        para(tf, t, size=12.5, color=c, bold=True, font=HEAD, first=True, space_after=2)
        para(tf, d, size=10.3, color=BODY, space_before=0, line=1.0)
    return s

# ---- Slide 17 : Roles
def s17():
    s = new_slide("Team Contributions & Roles", kicker="10b  -  Who did what", kcolor=BRAND)
    roles = [
        ("[ Student 1 ]", "Physics & Signal Engine", PHYS,
         ["fault_frequencies single source", "envelope demod + orbit + ISO", "Phase 1 verification"],
         "Vibration signal processing; physics-driven software design."),
        ("[ Student 2 ]", "ML & Validation", MODEL,
         ["cross-condition split logic", "transformer + transfer pipeline", "benchmark suite"],
         "Deep learning (transformers); honest metrics; domain transfer."),
        ("[ Student 3 ]", "XAI, RAG & Fusion", FUSE,
         ["SHAP + counterfactual", "physics-agreement check", "fusion gate orchestration"],
         "Explainable AI; information retrieval; expert fusion."),
        ("[ Student 4 ]", "API, Web & Deployment", DSP,
         ["FastAPI + WebSocket", "zero-build static site", "digital twin + hosting"],
         "Full-stack integration; professional web; deployment."),
    ]
    cw = 2.99; gx = 0.18; x0 = 0.60; y = 1.78; h = 3.95
    x = x0
    for nm, role, c, conts, skill in roles:
        panel(s, x, y, cw, h, fill=WHITE)
        rect(s, x, y, cw, 0.62, fill=c, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.10)
        rect(s, x, y+0.31, cw, 0.31, fill=c)
        _, hf = textbox(s, x+0.12, y+0.06, cw-0.24, 0.52, anchor=MSO_ANCHOR.MIDDLE)
        para(hf, nm, size=12, color=WHITE, bold=True, font=HEAD, align=PP_ALIGN.CENTER, first=True, space_after=1)
        para(hf, role, size=10, color=RGBColor(0xEC,0xF2,0xF9), bold=True, align=PP_ALIGN.CENTER, space_before=0)
        _, bf = textbox(s, x+0.20, y+0.78, cw-0.4, h-1.7)
        para(bf, "Key contributions", size=10, color=c, bold=True, font=HEAD, first=True, space_after=3)
        for cc in conts:
            para(bf, cc, size=10.3, color=BODY, bullet="-", space_before=3, line=1.0)
        _, sk = textbox(s, x+0.20, y+h-0.95, cw-0.4, 0.9)
        para(sk, "Skills gained", size=9.5, color=c, bold=True, font=HEAD, first=True, space_after=2)
        para(sk, skill, size=9.5, color=MUTED, line=1.0)
        x += cw + gx
    # collective learning
    panel(s, 0.60, 5.95, 12.13, 0.85, accent=BRAND)
    _, lf = textbox(s, 0.85, 6.04, 11.7, 0.7, anchor=MSO_ANCHOR.MIDDLE)
    para(lf, [("Collective:  ", {"color":BRAND,"bold":True,"size":12,"font":HEAD}),
              ("a multi-expert system under one principle - three co-equal experts, disagreement surfaced - shipped config-driven, tested and documented, and grounded in the difference between academic accuracy and industrial credibility.",
               {"color":BODY,"size":11})], first=True, line=1.05)
    return s

# ================================================================ build
builders = [s01, s02, s03, s04, s05, s06, s07, s08, s09, s10, s11, s12, s13, s14, s15, s16, s17]

def build(animated=True):
    # rebuild presentation fresh
    global prs, BLANK, _page
    prs = Presentation(); prs.slide_width = Inches(13.333); prs.slide_height = Inches(7.5)
    BLANK = prs.slide_layouts[6]; _page = {"n": 0}
    for b in builders:
        s = b()
        if animated:
            # animate content shapes (skip bg + top band = first 2)
            content = list(s.shapes)[2:]
            animate(s, content[:20])
    return prs

out_anim = os.path.join("C:\\Users\\kanav\\OneDrive\\Desktop", "PRISM_BEST_Presentation.pptx")
out_plain = os.path.join("C:\\Users\\kanav\\OneDrive\\Desktop", "PRISM_BEST_Presentation_NoAnim.pptx")

p = build(animated=True); p.save(out_anim)
p2 = build(animated=False); p2.save(out_plain)
print("SAVED:", out_anim)
print("SAVED:", out_plain)

# round-trip validation (catches malformed XML / corruption)
from pptx import Presentation as _P
for f in (out_anim, out_plain):
    t = _P(f)
    print("ROUNDTRIP OK:", f, "slides=", len(t.slides.__iter__.__self__._sldIdLst))
