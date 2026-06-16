"""
experts.py - the THREE diagnostic experts behind the fusion layer (Phase 8).

PRISM_BEST diagnoses a recording from three INDEPENDENT views, each of which
emits a per-class score vector over the shared class space (config fusion.classes,
== classes.names order) so they can be weighted and combined by the gate
(intelligence/fusion.py):

  PhysicsExpert - harmonic-series confirmed bearing-fault evidence (envelope comb +
                  modulation-depth gate). Reuses the physics engine's own helpers
                  so there is NO second copy of the physics (single source of truth).
  ModelExpert   - the frozen transformer's mean softmax over the recording's windows,
                  plus its anomaly head and prediction entropy as reliability signals.
  DspExpert     - classical signal processing: envelope fault-line comb energy gated
                  by impulsiveness (spectral kurtosis), cepstral rahmonic period
                  matching, and time-domain crest/kurtosis. Independent of the
                  physics confirmation logic on purpose (a distinct view).

GOVERNANCE: physics is ONE co-equal expert of three (decided 2026-06-17), not an
automatic veto. The experts only PRODUCE evidence here; the gate weights them and
fusion surfaces any dissent.

Everything runs on an in-memory signal array (ExpertInput), NOT a file path, so the
same experts score both ZHT1 (OROS) recordings and CWRU windows (gate training).

ASCII-only console output. All thresholds/gains are config-driven (config fusion.*).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from config import load_config
from physics import fault_frequencies as ff
from physics import cepstrum, kurtogram, spectral_kurtosis, spectrum
from physics.diagnose import _FAMILY_TO_CLASS, envelope_evidence


# -----------------------------------------------------------------------------
# common types
# -----------------------------------------------------------------------------
@dataclass
class ExpertInput:
    """One recording's accelerometer signal at model_fs, plus operating point.

    signal : 1-D accelerometer array ALREADY at fs (model_fs). Loaders/resampling
             happen upstream so an expert never touches a file.
    fs     : sampling rate of `signal` (Hz).
    rpm    : known shaft speed (RPM). REQUIRED - fault-frequency math at the wrong
             speed produces confidently wrong evidence (same rule as diagnose()).
    geom   : bearing geometry (defaults to config bearing).
    """
    signal: np.ndarray
    fs: float
    rpm: float
    geom: ff.BearingGeometry | None = None
    cfg: dict | None = None

    @property
    def fr_hz(self) -> float:
        return ff.fr_from_rpm(float(self.rpm))


@dataclass
class ExpertResult:
    """One expert's verdict. `scores` is a length-num_classes pseudo-probability
    vector over fusion.classes (non-negative, sums to 1)."""
    name: str
    available: bool
    scores: np.ndarray
    verdict: str
    confidence: float
    reliability: dict = field(default_factory=dict)
    detail: dict = field(default_factory=dict)

    def as_dict(self, classes: list[str]) -> dict:
        return {
            "name": self.name,
            "available": bool(self.available),
            "verdict": self.verdict,
            "confidence": round(float(self.confidence), 4),
            "scores": {c: round(float(s), 4) for c, s in zip(classes, self.scores)},
            "reliability": {k: round(float(v), 4) for k, v in self.reliability.items()},
        }


# -----------------------------------------------------------------------------
# helpers
# -----------------------------------------------------------------------------
def fusion_classes(cfg: dict) -> list[str]:
    return list(cfg["fusion"]["classes"])


def _normalize(raw: dict[str, float], classes: list[str]) -> np.ndarray:
    """Clip negatives, normalize to a probability vector; uniform if all zero."""
    v = np.array([max(0.0, float(raw.get(c, 0.0))) for c in classes], dtype=float)
    s = v.sum()
    if s <= 0:
        return np.full(len(classes), 1.0 / len(classes))
    return v / s


def _uniform_result(name: str, classes: list[str], note: str) -> ExpertResult:
    n = len(classes)
    return ExpertResult(name=name, available=False,
                        scores=np.full(n, 1.0 / n), verdict="unknown",
                        confidence=0.0, reliability={}, detail={"note": note})


def _amp_at_freq(freqs: np.ndarray, amp: np.ndarray, hz: float, tol_hz: float) -> float:
    """Strongest amplitude within +/- tol_hz of hz (0 if nothing in range)."""
    if hz <= 0 or len(freqs) == 0:
        return 0.0
    lo, hi = hz - tol_hz, hz + tol_hz
    mask = (freqs >= lo) & (freqs <= hi)
    return float(amp[mask].max()) if mask.any() else 0.0


def _argmax_verdict(scores: np.ndarray, classes: list[str]) -> tuple[str, float]:
    i = int(np.argmax(scores))
    return classes[i], float(scores[i])


# -----------------------------------------------------------------------------
# 1) PHYSICS expert
# -----------------------------------------------------------------------------
class PhysicsExpert:
    """Confirmed bearing-fault evidence -> per-class scores. Reuses the physics
    engine's envelope_evidence (single source of truth); never re-derives physics."""

    name = "physics"

    def score(self, inp: ExpertInput) -> ExpertResult:
        cfg = inp.cfg or load_config()
        classes = fusion_classes(cfg)
        gains = cfg["fusion"]["physics_expert"]
        pcfg = cfg["physics"]
        acc = np.asarray(inp.signal, dtype=float)
        fs = float(inp.fs)
        fr = inp.fr_hz
        geom = inp.geom or ff.BearingGeometry.from_config(cfg)

        lines = ff.fault_lines(fr, geom, cfg=cfg)
        bearing_lines = [l for l in lines if l.family != "shaft"]

        # demodulation band: mirror diagnose() (config band vs kurtogram optimal,
        # strongest confirmed evidence wins) so physics-expert == engine verdict.
        comb_fr = fr if bool(pcfg.get("shaft_comb_precedence", False)) else None
        kg_band = None
        adv = pcfg.get("advanced", {})
        if adv.get("enabled", False) and adv.get("use_kurtogram_band", False):
            try:
                opt = kurtogram.optimal_band(acc, fs, cfg=cfg)
                kg_band = [max(opt["low_hz"], 1.0), opt["high_hz"]]
            except Exception:  # noqa: BLE001 - kurtogram is best-effort
                kg_band = None
        ev = envelope_evidence(acc, fs, bearing_lines, cfg=cfg,
                               comb_fr_hz=comb_fr, kurtogram_band=kg_band)
        families = ev["families"]

        raw = {c: 0.0 for c in classes}
        raw["normal"] = float(gains["normal_prior"])
        n_confirmed = 0
        max_depth = 0.0
        for fam, d in families.items():
            cls = _FAMILY_TO_CLASS.get(fam)
            if cls not in classes:
                continue  # e.g. FTF/cage -> surfaced as a finding, not a fused class
            depth = float(d.get("mod_depth_pct", 0.0)) / 100.0
            confirmed = bool(d.get("confirmed"))
            gain = float(gains["confirmed_gain"] if confirmed else gains["unconfirmed_gain"])
            contrib = depth * gain
            raw[cls] += contrib
            raw["normal"] = max(0.0, raw["normal"] - contrib)
            if confirmed:
                n_confirmed += 1
                max_depth = max(max_depth, depth)

        scores = _normalize(raw, classes)
        verdict, conf = _argmax_verdict(scores, classes)

        shaft_conf = self._shaft_confidence(acc, fs, fr)
        reliability = {
            "shaft_conf": shaft_conf,
            "n_confirmed": float(n_confirmed),
            "max_mod_depth": float(max_depth),
        }
        return ExpertResult(self.name, True, scores, verdict, conf, reliability,
                            detail={"band_name": ev.get("band_name"),
                                    "families": {f: {"confirmed": bool(d.get("confirmed")),
                                                     "mod_depth_pct": d.get("mod_depth_pct")}
                                                 for f, d in families.items()}})

    @staticmethod
    def _shaft_confidence(acc: np.ndarray, fs: float, fr: float) -> float:
        """How cleanly the 1X line stands above the spectral noise floor, [0,1].
        A well-resolved 1X means the speed (and thus every fault line) is trusted."""
        try:
            f, a = spectrum.compute_spectrum(acc, fs)
            if len(f) < 4 or fr <= 0:
                return 0.0
            tol = max(fr * 0.05, (f[1] - f[0]) * 2)
            peak = _amp_at_freq(f, a, fr, tol)
            med = float(np.median(a)) + 1e-12
            ratio = peak / med
            return float(ratio / (ratio + 5.0))  # saturating: ratio>>5 -> ~1
        except Exception:  # noqa: BLE001
            return 0.0


# -----------------------------------------------------------------------------
# 2) MODEL expert (lazy torch; cached checkpoint)
# -----------------------------------------------------------------------------
_MODEL_CACHE: dict = {}


def _load_served_model(cfg: dict):
    """Load (and cache) the served checkpoint. Returns (model, ck, dev, stage) or
    None if torch / the checkpoint is unavailable. Mirrors api.service._cached_model
    but lives here so experts have no api.* dependency."""
    if "loaded" in _MODEL_CACHE:
        return _MODEL_CACHE["loaded"]
    loaded = None
    try:
        from model.serving import resolve_serve_checkpoint
        ckpt, stage = resolve_serve_checkpoint(cfg)
        if ckpt is not None:
            from xai.attribution import load_model
            model, ck, dev = load_model(ckpt, cfg=cfg)
            loaded = (model, ck, dev, stage)
    except Exception:  # noqa: BLE001 - model is optional; expert degrades gracefully
        loaded = None
    _MODEL_CACHE["loaded"] = loaded
    return loaded


class ModelExpert:
    """The frozen transformer's mean softmax over the recording windows."""

    name = "model"

    def score(self, inp: ExpertInput) -> ExpertResult:
        cfg = inp.cfg or load_config()
        classes = fusion_classes(cfg)
        loaded = _load_served_model(cfg)
        if loaded is None:
            return _uniform_result(self.name, classes, "model unavailable")
        try:
            import torch

            from ingestion.windowing import make_windows
            model, ck, dev, stage = loaded
            sig = np.asarray(inp.signal, dtype=float)
            windows = make_windows(sig, window_size=ck["window_size"],
                                   stride=ck["window_size"],
                                   normalize=cfg["windowing"]["normalize"], verbose=False)
            if len(windows) == 0:
                return _uniform_result(self.name, classes, "no full windows")
            with torch.no_grad():
                t = torch.from_numpy(windows).unsqueeze(1).to(dev)
                out = model(t)
                probs = torch.softmax(out["class_logits"], dim=1).cpu().numpy()
                anomaly = torch.sigmoid(out["anomaly"]).cpu().numpy() \
                    if "anomaly" in out else None
            mean_probs = probs.mean(axis=0)
            # align to fusion.classes order (model trained on classes.names order)
            names = list(cfg["classes"]["names"])
            scores = np.array([mean_probs[names.index(c)] if c in names else 0.0
                               for c in classes], dtype=float)
            scores = _normalize({c: s for c, s in zip(classes, scores)}, classes)
            verdict, conf = _argmax_verdict(scores, classes)

            entropy = float(-(mean_probs * np.log(mean_probs + 1e-12)).sum()
                            / np.log(len(mean_probs)))  # normalized [0,1]
            model_anomaly = float(np.mean(anomaly)) if anomaly is not None else float(1.0 - conf)
            reliability = {
                "model_anomaly": model_anomaly,
                "model_entropy": entropy,
                "n_windows": float(len(windows)),
            }
            return ExpertResult(self.name, True, scores, verdict, conf, reliability,
                                detail={"stage": stage, "arch": ck.get("arch")})
        except Exception as e:  # noqa: BLE001
            return _uniform_result(self.name, classes, f"model pass failed: {e}")


# -----------------------------------------------------------------------------
# 3) DSP expert
# -----------------------------------------------------------------------------
class DspExpert:
    """Classical signal processing, independent of the physics confirmation logic:
    envelope fault-line comb energy gated by impulsiveness (spectral kurtosis),
    boosted by cepstral rahmonic period matching, with time-domain crest/kurtosis
    deciding the 'normal' (non-impulsive) evidence."""

    name = "dsp"

    def score(self, inp: ExpertInput) -> ExpertResult:
        cfg = inp.cfg or load_config()
        classes = fusion_classes(cfg)
        g = cfg["fusion"]["dsp_expert"]
        pcfg = cfg["physics"]
        acc = np.asarray(inp.signal, dtype=float)
        fs = float(inp.fs)
        fr = inp.fr_hz
        geom = inp.geom or ff.BearingGeometry.from_config(cfg)
        tol_pct = float(pcfg["match_tolerance_pct"])
        n_harm = int(g["comb_harmonics"])

        # envelope spectrum demodulated in the KURTOGRAM-optimal band (the DSP way:
        # let impulsiveness pick the band). On the ZHT1 rig the impact resonance
        # sits at ~10.7-21 kHz, above the fixed config band - using the kurtogram
        # band is what makes the bearing comb visible. Falls back to the config band.
        demod_band = None
        try:
            opt = kurtogram.optimal_band(acc, fs, cfg=cfg)
            demod_band = [max(opt["low_hz"], 1.0), opt["high_hz"]]
        except Exception:  # noqa: BLE001
            demod_band = None
        ef, ea = spectrum.envelope_spectrum(acc, fs, band_hz=demod_band, cfg=cfg)
        env_mean = float(np.mean(ea)) + 1e-12

        # comb energy per bearing family (sum of envelope amplitude at x1..xN),
        # then aggregated to a class by MAX across its families - not sum - so
        # ball_fault (fed by both BSF and BDF) is not structurally double-counted
        # against single-family classes (outer_race=BPFO, inner_race=BPFI).
        # modulation-depth gate (same idea as physics): only count a harmonic whose
        # envelope amplitude rises a real fraction above the mean envelope level.
        # Genuine ZHT1 impacts measure 20-54% of mean; noise ripples ~9%, so the
        # configured min depth (15%) zeroes out healthy noise combs.
        min_depth = float(pcfg["envelope_min_mod_depth_pct"]) / 100.0
        funds = ff.fundamental_frequencies(fr, geom)
        comb = {c: 0.0 for c in classes}
        for fam in ("BPFO", "BPFI", "BSF", "BDF"):
            cls = _FAMILY_TO_CLASS.get(fam)
            if cls not in classes:
                continue
            base = funds[fam]
            energy = 0.0
            for k in range(1, n_harm + 1):
                hz = base * k
                tol = hz * tol_pct / 100.0
                depth = _amp_at_freq(ef, ea, hz, tol) / env_mean
                energy += max(0.0, depth - min_depth)  # above-noise comb energy only
            comb[cls] = max(comb[cls], energy)

        # impulsiveness gate (spectral kurtosis peak, normalized to its threshold)
        sk_peak_norm = 0.0
        try:
            skf, skv = spectral_kurtosis.spectral_kurtosis(acc, fs, cfg=cfg)
            sk_thr = float(pcfg["spectral_kurtosis"]["threshold"]) + 1e-9
            sk_peak_norm = float(max(0.0, np.max(skv)) / sk_thr)
        except Exception:  # noqa: BLE001
            sk_peak_norm = 0.0
        # gate is RELATIVE to the SK threshold: anything below it (incl. noise's
        # finite-sample SK fluctuations) is not impulsive and contributes no fault
        # evidence. sk_peak_norm = max_SK / threshold, so excess>0 only above it.
        excess = max(0.0, sk_peak_norm - 1.0)
        impulsive = excess / (excess + 1.0)  # [0,1): 0 below threshold

        # cepstral rahmonics -> boost the family whose fundamental matches a rahmonic
        rahmonic_boost = {c: 0.0 for c in classes}
        try:
            q, cq = cepstrum.real_cepstrum(acc, fs, cfg=cfg)
            for r in cepstrum.detect_rahmonics(q, cq, cfg=cfg)[:5]:
                rhz = float(r.get("frequency_hz", 0.0))
                for fam in ("BPFO", "BPFI", "BSF", "BDF"):
                    cls = _FAMILY_TO_CLASS.get(fam)
                    if cls not in classes or funds[fam] <= 0:
                        continue
                    if abs(rhz - funds[fam]) <= funds[fam] * tol_pct / 100.0:
                        rahmonic_boost[cls] = max(rahmonic_boost[cls], float(g["rahmonic_gain"]))
        except Exception:  # noqa: BLE001
            pass

        # time-domain impulsiveness (crest factor, excess kurtosis)
        rms = float(np.sqrt(np.mean(acc * acc))) + 1e-12
        crest = float(np.max(np.abs(acc))) / rms
        x = acc - acc.mean()
        kurt = float(np.mean(x ** 4) / (np.mean(x ** 2) ** 2 + 1e-12) - 3.0)

        # assemble scores: bearing-fault evidence is comb energy gated by
        # impulsiveness (+ rahmonic boost); 'normal' grows when the signal is
        # non-impulsive (low crest + low excess kurtosis).
        raw = {c: 0.0 for c in classes}
        sk_gain = float(g["sk_impulsive_gain"])
        for c in classes:
            if c == "normal":
                continue
            raw[c] = comb[c] * (sk_gain * impulsive) + rahmonic_boost[c]
        non_impulsive = float(1.0 - impulsive)  # below SK threshold -> ~1
        normal_bonus = 0.5 if (crest <= float(g["normal_crest_ref"])
                               and kurt <= float(g["normal_kurtosis_ref"])) else 0.0
        raw["normal"] = non_impulsive + normal_bonus  # quiet record reads normal

        scores = _normalize(raw, classes)
        verdict, conf = _argmax_verdict(scores, classes)
        reliability = {
            "sk_peak_norm": sk_peak_norm,
            "crest_factor": crest,
            "kurtosis": kurt,
        }
        return ExpertResult(self.name, True, scores, verdict, conf, reliability,
                            detail={"comb": {c: round(v, 4) for c, v in comb.items()}})


# -----------------------------------------------------------------------------
# run all three
# -----------------------------------------------------------------------------
def run_experts(inp: ExpertInput, *, with_model: bool = True) -> dict[str, ExpertResult]:
    """Score a recording with all experts. ModelExpert can be skipped (with_model)
    when the checkpoint is irrelevant (e.g. CWRU-only physics/DSP probes)."""
    cfg = inp.cfg or load_config()
    inp.cfg = cfg
    results: dict[str, ExpertResult] = {
        "physics": PhysicsExpert().score(inp),
        "dsp": DspExpert().score(inp),
    }
    if with_model:
        results["model"] = ModelExpert().score(inp)
    else:
        results["model"] = _uniform_result("model", fusion_classes(cfg), "skipped")
    return results
