"""
physics/spectrum.py -- Spectral analysis utilities for PRISM_BEST.

Public API (consumed by physics/diagnose.py):
  compute_spectrum(signal, fs, *, detrend=True, window="hann")
      -> tuple[np.ndarray, np.ndarray]   (freqs_hz, amplitude)

  envelope_spectrum(signal, fs, *, band_hz=None, cfg=None)
      -> tuple[np.ndarray, np.ndarray]   (freqs_hz, amplitude)

  detect_peaks(freqs, amp, *, min_prominence=None, max_peaks=20, cfg=None)
      -> list[dict]   [{"hz": float, "amp": float, "prominence": float}, ...]

  estimate_shaft_hz(signal, fs, *, search_band_hz=None, cfg=None)
      -> float

  resolve_shaft_hz(*, cfg=None, signal=None, fs=None, manual_rpm=None)
      -> tuple[float, str]   (fr_hz, source_str)

Design notes:
  - All parameters (band_hz, prominence multiplier, shaft search band) are read
    from config as the single source of truth; caller overrides are still accepted.
  - Window amplitude correction: divide rfft by sum(window), multiply by 2 (except DC).
    This gives true single-sided physical amplitude for a pure tone.
  - Butterworth bandpass uses sosfiltfilt for zero-phase, stable filtering.
    The high edge is clamped to 0.99 * Nyquist to prevent filter instability.
  - Peak prominence is expressed as a multiple of the median amplitude (noise floor),
    read from config["physics"]["peak_min_prominence"].
  - ASCII-only output (Windows cp1252 safe). No Unicode symbols anywhere.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.signal import butter, find_peaks, hilbert, sosfiltfilt, windows

from config import load_config


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve_cfg(cfg: dict | None) -> dict:
    """Return the loaded config, using the caller's dict if supplied."""
    return cfg if cfg is not None else load_config()


# ---------------------------------------------------------------------------
# 1. compute_spectrum
# ---------------------------------------------------------------------------

def compute_spectrum(
    signal: np.ndarray,
    fs: float,
    *,
    detrend: bool = True,
    window: str = "hann",
) -> tuple[np.ndarray, np.ndarray]:
    """Compute the single-sided amplitude spectrum of a real-valued signal.

    Parameters
    ----------
    signal : array_like, shape (N,)
        Input time-domain signal (e.g. accelerometer, units m/s^2).
    fs : float
        Sampling frequency in Hz.
    detrend : bool, optional
        If True (default), subtract the signal mean before windowing.
    window : str, optional
        Window function name.  Only "hann" is tested; anything accepted by
        scipy.signal.windows.get_window can be passed.

    Returns
    -------
    freqs_hz : ndarray, shape (N//2 + 1,)
        Frequency axis in Hz.
    amplitude : ndarray, shape (N//2 + 1,)
        Single-sided amplitude spectrum, corrected for the window so that a
        pure tone at frequency f with amplitude A produces a peak of ~A.

    Notes
    -----
    Amplitude correction:
      - Apply window to the (optionally de-meaned) signal.
      - FFT, take rfft magnitude.
      - Divide by sum(w)  -- normalises for window energy.
      - Multiply by 2     -- folds the two-sided spectrum onto one side.
      - DC bin (index 0) is NOT multiplied by 2 (it has no mirror image).
      - Nyquist bin (last bin for even-length N) is also NOT doubled, as it
        does not have a distinct mirror counterpart.
    """
    x = np.asarray(signal, dtype=np.float64)
    n = len(x)

    if detrend:
        x = x - x.mean()

    if window == "hann":
        w = windows.hann(n, sym=False)        # periodic Hann, standard for spectral analysis
    else:
        w = windows.get_window(window, n, fftbins=True)

    xw = x * w
    spectrum = np.fft.rfft(xw)
    amplitude = np.abs(spectrum) / w.sum()

    # Two-sided -> single-sided: double all bins except DC and Nyquist.
    amplitude[1:-1] *= 2.0

    freqs_hz = np.fft.rfftfreq(n, d=1.0 / fs)

    return freqs_hz, amplitude


# ---------------------------------------------------------------------------
# 2. envelope_spectrum
# ---------------------------------------------------------------------------

def envelope_spectrum(
    signal: np.ndarray,
    fs: float,
    *,
    band_hz: list[float] | None = None,
    cfg: dict | None = None,
    with_mean: bool = False,
) -> tuple[np.ndarray, np.ndarray] | tuple[np.ndarray, np.ndarray, float]:
    """Compute the envelope (Hilbert demodulation) spectrum.

    This is the demodulated spectrum in which bearing fault tones (BPFO, BPFI,
    BSF) appear at low frequency after stripping the high-frequency carrier.

    Steps
    -----
    1. Band-pass the raw signal to `band_hz` using a Butterworth filter
       (sosfiltfilt, zero-phase, order 4).  The high edge is clamped to
       0.99 * Nyquist to keep the filter well inside the valid range.
    2. Compute the analytic envelope: abs(hilbert(filtered)).
    3. Remove the mean of the envelope.
    4. Return compute_spectrum(envelope, fs).

    Parameters
    ----------
    signal : array_like, shape (N,)
        Input accelerometer signal (m/s^2).
    fs : float
        Sampling frequency in Hz.
    band_hz : [low, high], optional
        Bandpass limits in Hz.  Default: config["physics"]["envelope_band_hz"].
    cfg : dict, optional
        Config dict; loaded automatically if None.

    Returns
    -------
    freqs_hz, amplitude : as for compute_spectrum.
    """
    c = _resolve_cfg(cfg)
    if band_hz is None:
        band_hz = c["physics"]["envelope_band_hz"]

    nyq = 0.5 * fs
    low = float(band_hz[0])
    high = float(band_hz[1])

    # Clamp high edge below Nyquist to avoid instability.
    high = min(high, 0.99 * nyq)

    # Ensure low < high after clamping; if not, fall back to the full band.
    if low >= high:
        low = max(1.0, 0.01 * nyq)
        high = 0.99 * nyq

    sos = butter(4, [low, high], btype="bandpass", fs=fs, output="sos")
    filtered = sosfiltfilt(sos, np.asarray(signal, dtype=np.float64))

    envelope = np.abs(hilbert(filtered))
    env_mean = float(envelope.mean())
    envelope = envelope - env_mean

    freqs, amp = compute_spectrum(envelope, fs)
    if with_mean:
        # env_mean = mean envelope level BEFORE mean removal; lets callers
        # express a peak as a modulation depth (peak amp / mean level)
        return freqs, amp, env_mean
    return freqs, amp


# ---------------------------------------------------------------------------
# 3. detect_peaks
# ---------------------------------------------------------------------------

def detect_peaks(
    freqs: np.ndarray,
    amp: np.ndarray,
    *,
    min_prominence: float | None = None,
    max_peaks: int = 20,
    cfg: dict | None = None,
) -> list[dict[str, float]]:
    """Detect prominent spectral peaks.

    Parameters
    ----------
    freqs : ndarray
        Frequency axis (Hz), as returned by compute_spectrum.
    amp : ndarray
        Amplitude spectrum, same length as freqs.
    min_prominence : float, optional
        Absolute prominence threshold.  If None, derived from config as
        config["physics"]["peak_min_prominence"] * median(amp).
    max_peaks : int, optional
        Maximum number of peaks to return (default 20).
    cfg : dict, optional
        Config dict; loaded automatically if None.

    Returns
    -------
    list of dict
        Each dict has keys "hz" (float), "amp" (float), "prominence" (float).
        Sorted by amplitude DESCENDING.  Empty list if no peaks found.

    Notes
    -----
    The prominence multiplier in config["physics"]["peak_min_prominence"] is
    labelled "std above local noise floor" in the config comment but is used here
    as a multiple of the global median.  The median is a robust noise floor
    estimator that is insensitive to a few large tones.
    """
    c = _resolve_cfg(cfg)
    amp = np.asarray(amp, dtype=np.float64)
    freqs = np.asarray(freqs, dtype=np.float64)

    if min_prominence is None:
        multiplier = float(c["physics"]["peak_min_prominence"])
        noise_floor = float(np.median(amp))
        min_prominence = multiplier * noise_floor

    peaks_idx, props = find_peaks(amp, prominence=min_prominence)

    if len(peaks_idx) == 0:
        return []

    prominences = props["prominences"]
    results = [
        {
            "hz": float(freqs[i]),
            "amp": float(amp[i]),
            "prominence": float(prom),
        }
        for i, prom in zip(peaks_idx, prominences)
    ]

    results.sort(key=lambda d: d["amp"], reverse=True)
    return results[:max_peaks]


# ---------------------------------------------------------------------------
# 4. estimate_shaft_hz
# ---------------------------------------------------------------------------

def estimate_shaft_hz(
    signal: np.ndarray,
    fs: float,
    *,
    search_band_hz: list[float] | None = None,
    expected_hz: float | None = None,
    cfg: dict | None = None,
) -> float:
    """Estimate the shaft rotational frequency from the 1X spectral peak.

    Computes the full spectrum, restricts to the search band, and returns the
    frequency of the maximum-amplitude bin in that band.

    Parameters
    ----------
    signal : array_like, shape (N,)
        Accelerometer or velocity signal.
    fs : float
        Sampling frequency in Hz.
    search_band_hz : [low, high], optional
        Frequency band to search.  Default: config["shaft"]["fr_search_band_hz"].
    expected_hz : float, optional
        Bug 3.7 fix: when the shaft speed is already known (manual rpm), search
        expected_hz +/- config["shaft"]["fr_relative_window_pct"] % instead of
        the global band.  This keeps the 1X cross-check meaningful at ANY speed
        and immune to stronger unrelated tones elsewhere in the band.
        Takes precedence over search_band_hz.
    cfg : dict, optional
        Config dict; loaded automatically if None.

    Returns
    -------
    float
        Estimated shaft frequency in Hz.  Returns 0.0 if the band contains no
        spectrum bins.
    """
    c = _resolve_cfg(cfg)
    if expected_hz is not None and expected_hz > 0:
        pct = float(c["shaft"]["fr_relative_window_pct"])
        search_band_hz = [expected_hz * (1.0 - pct / 100.0),
                          expected_hz * (1.0 + pct / 100.0)]
    elif search_band_hz is None:
        search_band_hz = c["shaft"]["fr_search_band_hz"]

    low = float(search_band_hz[0])
    high = float(search_band_hz[1])

    freqs, amplitude = compute_spectrum(signal, fs)

    mask = (freqs >= low) & (freqs <= high)
    if not np.any(mask):
        return 0.0

    idx_in_band = np.argmax(amplitude[mask])
    band_freqs = freqs[mask]
    return float(band_freqs[idx_in_band])


# ---------------------------------------------------------------------------
# 5. resolve_shaft_hz
# ---------------------------------------------------------------------------

def resolve_shaft_hz(
    *,
    cfg: dict | None = None,
    signal: np.ndarray | None = None,
    fs: float | None = None,
    manual_rpm: float | None = None,
) -> tuple[float, str]:
    """Resolve the shaft rotational frequency according to the config strategy.

    The strategy is read from config["shaft"]["speed_strategy"]:
      - "manual"  : use manual_rpm if supplied, else config["shaft"]["rpm"].
      - "auto_1x" : estimate from the 1X peak; requires signal and fs.

    Parameters
    ----------
    cfg : dict, optional
        Config dict; loaded automatically if None.
    signal : array_like, optional
        Signal for "auto_1x" strategy.
    fs : float, optional
        Sampling frequency for "auto_1x" strategy.
    manual_rpm : float, optional
        Override RPM for "manual" strategy; ignored for "auto_1x".

    Returns
    -------
    fr_hz : float
        Shaft frequency in Hz.
    source_str : str
        Human-readable source description, e.g. "manual:2002rpm" or
        "auto_1x:33.456Hz".

    Raises
    ------
    ValueError
        If the strategy is unknown, or if "auto_1x" is requested but signal/fs
        are not supplied.
    """
    c = _resolve_cfg(cfg)
    strategy = str(c["shaft"]["speed_strategy"]).strip().lower()

    if strategy == "manual":
        rpm = float(manual_rpm) if manual_rpm is not None else float(c["shaft"]["rpm"])
        fr = rpm / 60.0
        source = f"manual:{rpm:.4g}rpm"
        return fr, source

    elif strategy == "auto_1x":
        if signal is None or fs is None:
            raise ValueError(
                "resolve_shaft_hz: strategy='auto_1x' requires both signal and fs to be supplied."
            )
        fr = estimate_shaft_hz(signal, fs, cfg=c)
        source = f"auto_1x:{fr:.3f}Hz"
        return fr, source

    else:
        raise ValueError(
            f"resolve_shaft_hz: unknown speed_strategy '{strategy}'. "
            "Expected 'manual' or 'auto_1x'."
        )


# ---------------------------------------------------------------------------
# __main__ demonstration block (ASCII-only output)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("physics.spectrum -- self-test / demonstration")
    print("=" * 60)

    rng = np.random.default_rng(42)
    FS = 51200.0          # Hz -- matches config resample.model_fs
    DURATION = 1.0        # seconds
    N = int(FS * DURATION)
    t = np.arange(N) / FS

    # Synthetic signal:
    #   - 33.4 Hz shaft tone (1X)
    #   - 3000 Hz carrier amplitude-modulated at 105 Hz (simulated bearing tone)
    #   - Gaussian noise

    SHAFT_HZ = 33.4
    MOD_HZ   = 105.0
    CARRIER_HZ = 3000.0

    shaft_tone = 1.0 * np.sin(2 * math.pi * SHAFT_HZ * t)
    carrier    = (1.0 + 0.5 * np.sin(2 * math.pi * MOD_HZ * t)) * np.sin(
        2 * math.pi * CARRIER_HZ * t
    )
    noise      = 0.05 * rng.standard_normal(N)
    signal     = shaft_tone + carrier + noise

    # ------------------------------------------------------------------
    # 1. compute_spectrum
    # ------------------------------------------------------------------
    freqs, amp = compute_spectrum(signal, FS)
    shaft_bin  = int(round(SHAFT_HZ * N / FS))
    # Nearest-bin amplitude at shaft frequency
    shaft_amp  = float(amp[np.argmin(np.abs(freqs - SHAFT_HZ))])
    print(f"\n[compute_spectrum]")
    print(f"  Spectrum length : {len(freqs)} bins")
    print(f"  Freq resolution : {FS / N:.4f} Hz/bin")
    print(f"  Amplitude at {SHAFT_HZ} Hz (expected ~1.0): {shaft_amp:.4f}")

    # ------------------------------------------------------------------
    # 2. detect_peaks
    # ------------------------------------------------------------------
    peaks = detect_peaks(freqs, amp, max_peaks=5)
    print(f"\n[detect_peaks] top {len(peaks)} peak(s):")
    for pk in peaks:
        print(f"  {pk['hz']:8.2f} Hz  amp={pk['amp']:.4f}  prom={pk['prominence']:.4f}")

    # ------------------------------------------------------------------
    # 3. estimate_shaft_hz
    # ------------------------------------------------------------------
    fr_est = estimate_shaft_hz(signal, FS)
    print(f"\n[estimate_shaft_hz]")
    print(f"  True shaft : {SHAFT_HZ} Hz")
    print(f"  Estimated  : {fr_est:.4f} Hz  (error {abs(fr_est - SHAFT_HZ):.4f} Hz)")

    # ------------------------------------------------------------------
    # 4. envelope_spectrum -- modulation at MOD_HZ should appear
    # ------------------------------------------------------------------
    e_freqs, e_amp = envelope_spectrum(signal, FS)
    mod_amp = float(e_amp[np.argmin(np.abs(e_freqs - MOD_HZ))])
    print(f"\n[envelope_spectrum]")
    print(f"  Modulation tone at {MOD_HZ} Hz in envelope spectrum: amp={mod_amp:.4f}")
    env_peaks = detect_peaks(e_freqs, e_amp, max_peaks=3)
    print(f"  Top envelope peaks:")
    for pk in env_peaks:
        print(f"    {pk['hz']:8.2f} Hz  amp={pk['amp']:.6f}")

    # ------------------------------------------------------------------
    # 5. resolve_shaft_hz -- manual strategy
    # ------------------------------------------------------------------
    fr_manual, src_manual = resolve_shaft_hz(manual_rpm=2002.0)
    print(f"\n[resolve_shaft_hz] manual")
    print(f"  fr = {fr_manual:.4f} Hz  source = {src_manual}")

    # auto_1x strategy with the synthetic signal
    # temporarily override search band to cover SHAFT_HZ
    cfg_live = load_config()
    fr_auto, src_auto = resolve_shaft_hz(cfg=cfg_live, signal=signal, fs=FS)
    print(f"\n[resolve_shaft_hz] strategy from config: '{cfg_live['shaft']['speed_strategy']}'")
    print(f"  fr = {fr_auto:.4f} Hz  source = {src_auto}")

    print("\n" + "=" * 60)
    print("Done. All functions executed without error.")
    print("=" * 60)
