# PRISM_BEST Presentation Deck Prompt for Claude Design

## PROJECT OVERVIEW
Create a **professional engineering presentation deck** (max 17 slides, 10-12 min runtime) for **PRISM_BEST**: a physics-informed bearing & rotor health-monitoring system for the ZHT1 rotor test bench. The system demonstrates three co-equal experts (physics, ML transformer model, DSP) fused by a condition-aware gate, with disagreement **always surfaced, never hidden**.

---

## PRESENTATION REQUIREMENTS

### Slide Structure (17 slides max, in order)

1. **Title Slide**
   - Project: PRISM_BEST (Physics-Informed Rotor & bearing System Monitoring with Explainability And Stability Through Bayesian Expert Synthesis)
   - Rig: ZHT1 rotor test bench (bearing + shaft + rotor disc only, no gearbox)
   - Mentor: [Mentor Name]
   - Roll No.: [Your Roll No.]
   - Student Names: [All 3 student names]
   - BEST Institute branding
   - Professional gradient background (dark theme with accent colors)

2. **Table of Contents**
   - Bullet list of all major sections
   - Clean navigation visual
   - Icons for each section (optional, high-quality)

3. **Background & Problem Statement**
   - Industrial context: bearing health monitoring is critical for predictive maintenance
   - Challenge: distinguishing bearing fault types (inner race, outer race, ball defect) from vibration data
   - Why ZHT1 matters: controlled lab environment for fault injection validation
   - Why physics-first matters: V1 was ML-first (99.93% CWRU accuracy → meaningless on real rig); V2 inverts to physics = ground truth
   - Visual: diagram showing bearing cross-section with fault types (inner race, outer race, ball)

4. **Scope & Utility**
   - **Scope**: Post-run OROS recording diagnosis + live monitor mode; both use one shared engine
   - **Two delivery modes**: (1) Upload → structured report, (2) Live stream from NVGate DAQ
   - **Primary users**: Lab technicians (Expert view = FFT peaks, thresholds) + Plant operators (Operator view = plain-language state + action)
   - **Utility**: Early bearing fault detection → reduced unplanned downtime, lower repair costs, safer operation
   - Visual: two-panel interface mockup (Expert/Operator view split) OR simple system-context diagram

5. **Objectives**
   - Bullet list (6-8 items):
     1. Physically correct diagnosis traced to matched theoretical fault frequencies
     2. ML model validated across operating conditions (leave-one-speed/load-out, never random)
     3. Genuine XAI: SHAP + counterfactual + physics-agreement proof
     4. Non-gimmicky RAG: grounded in real standards (ISO 20816), cites sources, machine-specific
     5. Config-driven architecture (rates, geometry, classes all in one YAML)
     6. Professional bespoke website, not AI-generated template
     7. Three co-equal experts fused by condition-aware gate; disagreement surfaced
     8. Digital twin for validation & demo without hardware
   - Visual: icons or badges for each objective

6-7. **Literature Survey** (split across 2 slides if space needed)
   - **Slide 6a - Bearing Fault Physics Fundamentals**
     - Rolling-element bearing fault frequencies (BPFO, BPFI, BSF/BDF, FTF)
     - Envelope demodulation (Hilbert) to recover impulsive signatures
     - Shaft harmonics and sidebands as diagnostic cues
     - Key sources: ISO 20816 (vibration severity), SKF bearing manuals, bearing fault diagnosis literature
   - **Slide 6b - ML for Condition Monitoring & XAI**
     - Why deep models on raw waveforms (no manual feature extraction): self-attention can relate high-frequency resonances to modulation envelope (global dependency, not local)
     - Why transformer > CNN/RNN for this task: global receptive field without feature engineering, best calibration (log-loss metric)
     - XAI approaches: frequency-band occlusion, SHAP, counterfactual
     - Digital twin validation patterns
     - Key sources: DFT/FFT signal processing, Kurtosis/cepstrum for impulsive detection, transformer architectures, bearing diagnostics literature

8. **Architecture & UML Diagrams**
   - **Title**: System Architecture & Design
   - **Two UML Diagrams (required)**:
     1. **Component Diagram**: 
        - Components: Ingestion (OROS loader, resample, windowing) | Physics Engine (fault_frequencies, spectrum, envelope, orbit, iso_levels, diagnose) | Model (CWRU pretraining, ZHT1 transfer, transformer) | XAI (SHAP, counterfactual, physics_agreement) | RAG (knowledge base, advisor) | Intelligence/Fusion (three experts, gate) | API (FastAPI) | Website (zero-build static site)
        - Storage interface (SQLite local, Postgres hosted)
        - Sources: NVGate (hardware rig) | Digital Twin (synthetic OROS)
        - Show flows: OROS .txt → Ingestion → Physics → Model → XAI → Fusion → API → Website
     2. **Activity Diagram**:
        - Start: User uploads OROS .txt or live NVGate stream
        - Ingestion: Parse, resample to model_fs (51.2 kHz), window normalize
        - Parallel paths:
          - Physics path: FFT → envelope demod → peak matching vs theoretical fault lines → CONFIRMED/UNCONFIRMED families
          - Model path: Window inference → 3 heads (class, health index, anomaly) → per-window confidence + entropy
          - DSP path: Kurtogram band selection → spectral kurtosis → cepstral rahmonic check
        - Fusion: Reliability-gated weighted combine of 3 experts → final verdict + dissent flag
        - Advisory: RAG retrieval + grounded advice → storage
        - End: Report rendered on website (both views)
   - **Block Diagram** (simplified):
     - Input → Ingestion → Physics | Model | DSP (parallel) → Fusion Gate → Report → Website
     - Show feedback loop: physics also used for *training* label (closed-loop validation)
   - Visual quality: clean, professional, no clutter; use consistent colors (physics=blue, model=orange, DSP=green, fusion=purple)

9. **Techniques & Tools Used**
   - **Physics Techniques**: 
     - FFT (DFT via scipy.fft)
     - Hilbert envelope demodulation (scipy.signal.hilbert)
     - Kurtogram for optimal demodulation band (fast 1/3-binary tree, Antoni 2007)
     - Cepstrum + rahmonic detection
     - Spectral kurtosis (impulsiveness detection, STFT estimator)
     - ISO 20816 severity banding (velocity RMS)
   - **ML Techniques**:
     - Two-stage transfer learning: CWRU pretrain (48 kHz, 4-class) → ZHT1 fine-tune (51.2 kHz, physics-labelled)
     - Cross-condition leave-one-speed-out validation (NEVER random split)
     - Transformer encoder: strided-conv tokenizer + self-attention
     - 3-head output: class (softmax) + health index (0–100, regression) + anomaly (binary)
     - Loss weighting: class=1.0, anomaly=0.3, health=0.1
   - **XAI Techniques**:
     - Frequency-band occlusion: mask band-by-band, observe confidence drop
     - Kernel SHAP: per-frequency-band Shapley values
     - Counterfactual: GD optimization to find minimal waveform change → flips to 'healthy'
   - **Tools & Libraries**:
     - Python 3.12, PyTorch (transformer), NumPy/SciPy (signal processing)
     - FastAPI (REST + WebSocket API)
     - ChromaDB + MiniLM embeddings (RAG retrieval)
     - SQLite + Supabase Postgres (persistence)
     - Plotly (server-side chart arrays, rendered client-side)
     - Zero-build static site (HTML/CSS/Canvas, Vite for dev only)
     - Git + GitHub (version control & CI/CD)
   - Visual: 2-column tech stack (left=backend Python ecosystem, right=frontend static web)

10. **Key Results & Snapshots** (selective, proof-focused)
    - **Slide title**: Most Relevant Results & Achievements
    - **What to include** (NOT all results, only what proves rubric points):
      1. **Transformer Calibration Win** (Design/Innovation + Technical Understanding):
         - Screenshot/table: Model benchmark results showing transformer log-loss = 0.14 (best), macro-F1 = 0.945 (top tier, within noise of CNN-1D 0.943)
         - Caption: "Transformer is among the top classifiers AND the best-calibrated model (lowest log-loss), making it ideal for the reliability signal that weights the fusion gate."
         - Why this matters: Only use this framing. NOT "transformer is the best overall" (it's tied with CNN-1D on macro-F1; the tie-breaker is calibration).
      2. **Physics-Agreement Validation** (Technical Understanding + Final Prototype):
         - Show 1 small plot: overlay of model's SHAP frequency importance vs physics' theoretical BPFO/BPFI comb on a known fault case (IR007 bearing)
         - Caption: "Model independently learns the physics-predicted fault frequencies with zero knowledge of the bearing geometry. Agreement = credibility."
      3. **Cross-Condition Generalization** (Technical Understanding):
         - One line: "ZHT1 leave-one-speed-out validation macro-F1 = 0.992 (min 0.953 across 10 speed holdouts) — model generalizes across 300–3000 rpm without overfitting."
      4. **Digital Twin Capability** (Final Prototype):
         - One small screenshot: Twin page showing condition picker (normal/outer_race/inner_race/ball_fault) + start/stop button + live raw waveform preview
         - Caption: "Digital twin emits synthetic OROS .txt on cadence; full pipeline (physics → model → fusion → report) runs without hardware for validation & demo."
      5. **Web UI Professionalism** (Documentation & Presentation):
         - One hero screenshot: Workbench page (model headline + readable XAI viz + conditional severity + physics grid in professional layout)
         - Caption: "Production-ready interface: Expert view (FFT peaks, thresholds) + Operator view (plain language state + action) served on zero-build static site."
    - **Layout**: Small screenshots or plots arranged left-right, each with 1-line caption
    - **NO**: dumping all benchmark charts; NO: showing every test result; NO: low-quality phone mockups

11-14. **Flexible Content Blocks** (4 slides, tailored to rubric & project depth)
    
    **Slide 11: Data Pipeline & Labelling Procedure**
    - How ground truth is established: physics.diagnose() assists by-hand FFT-vs-formula labelling (human approves)
    - Manifest system: one row per recording (speed, load, bearing serial, health state, replicate)
    - Dataset: ZHT1 2026 campaign (healthy + defective outer-race bearing, 300–3000 rpm x 3 loads x replicates)
    - Ingestion robustness: latin-1 encoding, row-count trust (not header pre-write), polyphase resampling
    - Visual: flowchart (upload OROS → ingest → physics diagnose → hand label via docs/labelling_procedure.md → manifest.csv)
    
    **Slide 12: Model Training & Validation Strategy**
    - Stage 1: CWRU pretrain on 48 kHz data (leave-one-load-out CWRU benchmark, 3-arch race)
    - Stage 2: ZHT1 transfer fine-tune on physics-labelled recordings (leave-one-speed-out cross-condition, frozen architecture)
    - Why cross-condition (not random): random splits on ZHT1 would show 0.99+ but model fails on held-out speeds → honest metric = leave-one-speed-out
    - Hyperparameters: 16384-sample window (10+ shaft revolutions), transformer 12-head self-attention, batch 64, lr 1e-3 (pretrain) / 1e-4 (transfer)
    - Honest metrics: accuracy, balanced accuracy (per-class F1), macro-F1 (minority classes), ROC-AUC, log-loss (calibration)
    - Visual: two-stage pipeline flowchart + one table row showing CWRU vs ZHT1 macro-F1 side-by-side
    
    **Slide 13: Fusion Gate & Expert Weights**
    - Three co-equal experts: 
      1. Physics expert: reuses physics.diagnose() envelope evidence (CONFIRMED/UNCONFIRMED families + modulation depth)
      2. Model expert: transformer mean softmax + anomaly/entropy as reliability signals
      3. DSP expert: kurtogram-band envelope comb + spectral kurtosis + cepstral rahmonic (independent of physics)
    - Analytic gate (shipping): base weights (physics 0.40, model 0.35, DSP 0.25) scaled by condition-aware reliability (speed_norm, shaft_conf, model_entropy, sk_peak, iso_zone)
    - Learned gate: GateNet (tiny 8-hidden) trained on ZHT1 faults (cross-condition holdout)
    - **Dissent flag**: when experts disagree (variance in posterior > threshold), flagged in report for operator awareness
    - Visual: 3x4 heatmap (experts = rows, conditions = cols) showing how expert weights shift with speed/load; OR simple bar chart (gate input reliability features) showing effect size
    
    **Slide 14: Deployment & Live Operation**
    - Architecture: Python backend (FastAPI at :8000) + static website (zero-build HTML/Canvas, no npm in production)
    - Two sources (runtime toggle):
      1. NVGate hardware: live DAQ export to watched folder
      2. Digital twin: synthetic OROS emitted on cadence (validation/demo only)
    - Persistence: SQLite local (lab) | Supabase Postgres (hosted)
    - WebSocket broadcast: live diagnoses pushed to all connected clients
    - Deployment target: Hugging Face Spaces Docker (CPU torch, RAG store built at image-build time, zero secrets in repo)
    - Live monitor: watcher polls incoming folder every 5s, diagnoses in background thread, pushes report + charts to /ws
    - Visual: deployment diagram (NVGate rig / Twin engine → incoming_dir → watcher thread → physics/model/dsp in parallel → fusion → WebSocket → website)

15. **Key Highlights & Deliverables**
    - **Slide title**: Project Achievements & Key Deliverables
    - **Content** (bullet list, 8-10 items):
      1. ✓ Physics engine (fault_frequencies = single source of truth, automated peak matching, orbit/ISO analysis)
      2. ✓ Transformer model (CWRU pretrain 0.945 F1 → ZHT1 transfer 0.992 F1, best-calibrated)
      3. ✓ Genuine XAI (SHAP, counterfactual, physics-agreement proof on known cases)
      4. ✓ Non-gimmicky RAG (ChromaDB knowledge base, 4-result retrieval, cites ISO 20816 / datasheets)
      5. ✓ Three-expert fusion gate (physics + model + DSP, condition-aware weighting, dissent surfaced)
      6. ✓ Digital twin (synthetic signal generation, OROS .txt writer, lives in config sources)
      7. ✓ Professional website (zero-build static site, Expert/Operator views, responsive design, 3 themes)
      8. ✓ Full-stack API (FastAPI /diagnose, /explain, /bench, WebSocket /ws, persistent storage)
      9. ✓ Config-driven architecture (one YAML source of truth: rates, geometry, classes, thresholds)
      10. ✓ Honest validation (cross-condition splits, no data leakage, end-to-end verified)
    - Visual: grid of achievement badges or checkmarks (professional icons)

16. **Professional & Technical Learning**
    - **Slide title**: Learning Outcomes & Insights
    - **Content** (6-8 bullet points):
      1. **Physics First**: Inverted the typical ML-first approach. Ground truth from bearing geometry + FFT theory, not a training label. Enabled honest model validation.
      2. **Cross-Condition Validation**: Random splits on vibration data are deceptive. Holding out entire operating conditions (speed/load) revealed model was much weaker than CWRU random-split claimed.
      3. **XAI as Proof, Not Decoration**: SHAP + counterfactual are not explanatory post-hoc; they close a loop with physics and build credibility.
      4. **Transformer Strength**: Self-attention's global receptive field matters for modulation patterns (bearing faults). Beats local-only convolutions. Calibration (not just accuracy) is the real win for fusion gating.
      5. **Config-Driven Design**: One YAML avoids scattered magic numbers and enables experimenting with rates, geometry, thresholds without code changes.
      6. **Expert Fusion**: Three independent channels (physics, model, DSP) surfacing disagreement (not hiding it) is more credible than a single black-box model.
      7. **Digital Twin Insight**: Synthetic data is invaluable for validation & demo but must be explicitly gated out of training (model.datamodule refuses twin-sourced recordings).
      8. **Professional Simplicity**: Zero-build static site (HTML/Canvas) scales and deploys easier than a bundled SPA; Plotly server-side chart arrays reduce client JS bloat.

17. **Individual Roles & Learning Outcomes** 
    - **Slide title**: Team Contributions & Individual Roles
    - **Content** (3 sections, one per student or adapt as needed):
      - **Student 1**: [Description of role — e.g., Physics engine architecture & bearing fault frequency derivation; led Phase 1 verification]
        - Key contributions: fault_frequencies.py single source, envelope demodulation pipeline, orbit analysis, iso_levels integration
        - Skills gained: vibration signal processing, bearing diagnostics, physics-driven software design
      - **Student 2**: [Description of role — e.g., ML model design, training & cross-condition validation; led Phase 3]
        - Key contributions: datamodule cross-condition split logic, transformer architecture integration, benchmark suite, transfer learning pipeline
        - Skills gained: deep learning (transformers), honest metrics & validation, cross-domain transfer
      - **Student 3**: [Description of role — e.g., XAI, RAG advisor, API integration & website; led Phases 4-7]
        - Key contributions: SHAP analysis, counterfactual optimization, physics-agreement check, ChromaDB knowledge base, fusion gate orchestration, FastAPI design, static site architecture
        - Skills gained: explainable AI, information retrieval, full-stack integration, professional web design
    - **Collective Learning**: 
      - Integrated a multi-expert system under one physics-first design philosophy
      - Shipped a production-ready system (config-driven, tested, documented) from scratch in one iteration
      - Understood the difference between academic accuracy (CWRU random split) and industrial credibility (cross-condition validation)

---

## VISUAL DESIGN GUIDELINES

- **Theme**: Professional engineering/industrial (dark background with accent colors)
- **Color Palette**: 
  - Primary: Deep blue or graphite (background)
  - Accents: Emerald green (physics), electric blue (model), amber/orange (DSP), purple (fusion)
  - Text: Off-white / light gray (high contrast)
- **Typography**: 
  - Headings: Bold, sans-serif (Inter / Roboto / Segoe UI)
  - Body: Clean sans-serif, readable at any distance
  - Code/formulas: Monospace (JetBrains Mono / Courier New)
- **Animations**: 
  - Slides: smooth fade-in/slide transitions (not distracting)
  - Diagrams: progressive reveal (e.g., UML components appear left-to-right)
  - Charts/metrics: optional subtle draw/animate-in (numbers count up if present)
  - Emphasis: highlight key points with subtle pulse or underline
  - NO: spinning logos, excessive animations, auto-playing video, "cool factor" over clarity
- **Layout**:
  - Single-column for readability on projector
  - Whitespace balanced (not cramped)
  - Charts/diagrams left-aligned or centered with captions below
  - Text bulleted, not paragraphs (one idea per bullet)
- **Graphics**:
  - UML diagrams: clean, professional (ArchiMate or standard UML notation)
  - Charts: from actual benchmark results (DO NOT invent numbers)
  - Screenshots: 1-2 per slide max, cropped to focus on key feature, high DPI
  - Icons: consistent, professional, available (Feather / Heroicons / Font Awesome level quality)
  - NO: clipart, AI-generated abstract visuals, stock photos of random engineers

---

## CONTENT INTEGRITY RULES

1. **No Exaggeration**: 
   - Transformer is NOT "the best model overall" — it is **among the top classifiers and the best-calibrated model**, making it ideal for the fusion gate's reliability signal.
   - Reason: On CWRU macro-F1, transformer (0.945) is statistically tied with CNN-1D (0.943); both beat classical models. The tiebreaker is log-loss (calibration) — only transformer has it.
   
2. **Ground Numbers in Fact**:
   - Macro-F1 = 0.945 (CWRU leave-one-load-out cross-validation)
   - Macro-F1 = 0.992 (ZHT1 leave-one-speed-out mean over 10 holdouts, Stage-2 transfer)
   - Log-loss = 0.14 (transformer) vs 0.23+ (best tree) — real, measured
   - Window size = 16,384 samples (51.2 kHz = ~10.7 shaft revolutions at 2000 rpm)
   - All other numbers come from config.yaml or verified test output

3. **Honest Validation Claims**:
   - NO: "trained on random 80/20 split" (leakage, misleading)
   - YES: "cross-condition leave-one-speed-out, 10-fold holdout, honest macro-F1 0.992"
   
4. **XAI is Real**:
   - Show actual SHAP frequency bands or counterfactual perturbation, not fabricated visualizations
   - Proven physics-agreement on IR007 (BPFI comb) and OR007 (BPFO comb) real cases
   
5. **No Invention of Results**:
   - Only include benchmarks/snapshots that exist in the codebase (benchmarks/results/charts/, .tmp_qa/shots/, tests/verify_*.py outputs)
   - If a number is not in config.yaml or verified code, do not claim it

---

## PRESENTATION FLOW & TIMING (10–12 min total)

- **Intro (1 min)**: Slide 1 (title) + Slide 2 (ToC)
- **Context (1.5 min)**: Slides 3–5 (background, scope, objectives) — establish why this matters
- **Literature (1 min)**: Slides 6–7 (survey) — credibility of approach
- **Design (2 min)**: Slides 8–10 (architecture, UML, techniques, results) — how it works & proof it works
- **Depth (3 min)**: Slides 11–14 (flexible content: pipeline, training, fusion, deployment) — technical substance
- **Conclusion (1.5 min)**: Slides 15–17 (highlights, learning, roles) — what was achieved, what was learned

---

## DECK SPECIFICATIONS

- **Format**: 16:9 widescreen (modern projector standard)
- **Slide count**: ≤17
- **Speaker notes**: Optional (can add presenter talking points if desired)
- **Animations**: Present but not distracting (smooth transitions, progressive reveals on diagrams)
- **Embedded assets**: Links to actual benchmark charts (benchmarks/results/charts/*.png) if available; otherwise describe narrative
- **Accessibility**: High contrast text, readable fonts at 15+ feet, no pure red-on-blue or other problematic combos

---

## WHAT NOT TO INCLUDE

- Stock footage or video (static presentation)
- "Powered by AI" tagline or AI-generated abstract art
- Generic placeholder slides (every slide must contain project-specific information)
- Unverified claims ("fastest", "most accurate", "state-of-the-art") without data
- Decorative elements that distract from content (spinning diagrams, auto-playing animations)
- Sensitive information (Supabase credentials, API keys, lab equipment IP addresses — all removed from YAML before deck)
- Historical V1 comparisons unless they illustrate why V2 is better (e.g., "V1 random-split accuracy was misleading because...")

---

## DECK SUCCESS CRITERIA (per project rubric)

1. **Utilization of BEST Coursework & Facilities (5 marks)**
   - Clearly show how the ZHT1 rig, bearing geometry, OROS DAQ, and lab environment are integral to the project
   - Mention config.yaml values confirmed through physical measurement or lab procedure

2. **Design Approach / Innovation (5 marks)**
   - Physics-first methodology (inversion of typical ML-first approach)
   - Three-expert fusion with dissent surfacing (novelty over single black-box)
   - Digital twin integration (demonstration without hardware)
   - Config-driven architecture (generalizability)

3. **Technical Understanding & Clarity of Scope (10 marks)**
   - Clear system identity (post-run diagnosis + live monitor, one engine, two views)
   - UML component + activity diagrams present and legible
   - Correct framing of model strength (calibration, not raw accuracy)
   - Cross-condition validation explained (honest metric)
   - Phase dependencies and gating clear

4. **Final Prototype / Analysis Implementation (5 marks)**
   - Working website (Workbench, Dashboard, History pages shown)
   - Live API with WebSocket
   - Digital twin capability demonstrated
   - Fusion gate output (3 expert scores + dissent + final verdict) visible in report

5. **Documentation & Presentation (5 marks)**
   - Slides are self-explanatory (audience should follow without presenter)
   - Space used effectively (not empty, not cramped)
   - Accurate content (no typos, numbers match source)
   - Professional layout and typography
   - Logical flow from problem → solution → results → learning

---

## FINAL NOTES

- The deck must feel like an engineering system presentation, not a report-in-slides
- Every slide must earn its place: "Why am I showing this now?"
- Selective results (not comprehensive): a well-chosen calibration plot beats 10 benchmark tables
- UML diagrams are mandatory and must be professional quality
- Animations should enhance understanding (progressive reveal of architecture) not distract
- The presenter should be able to speak naturally for 10–12 min with these slides as visual support, not read them verbatim

---

**Ready to build. This prompt captures the full scope, constraints, and spirit of PRISM_BEST. Use Claude Design to create slides that showcase the engineering rigor, physics-first design philosophy, and professional execution of a system that makes bearing health monitoring credible, explainable, and production-ready.**
