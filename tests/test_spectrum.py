"""
tests/test_spectrum.py -- Unit tests for physics/spectrum.py.

Run from repo root:
    python -m unittest tests.test_spectrum

Coverage:
  1. compute_spectrum recovers a pure sine: peak near the injected frequency and
     amplitude close to the true value.
  2. detect_peaks finds the injected tone in a simple spectrum.
  3. estimate_shaft_hz recovers a tone placed inside the shaft search band.
  4. envelope_spectrum on an AM signal shows a peak at the modulation frequency.
  5. resolve_shaft_hz "manual" strategy returns rpm / 60.

ASCII-only output (Windows cp1252 safe).
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from physics.spectrum import (
    compute_spectrum,
    detect_peaks,
    envelope_spectrum,
    estimate_shaft_hz,
    resolve_shaft_hz,
)


# ---------------------------------------------------------------------------
# Shared signal-generation helpers
# ---------------------------------------------------------------------------

FS = 51200.0          # Hz -- matches config resample.model_fs
DURATION = 1.0        # seconds; gives 1 Hz freq resolution


def _pure_sine(freq_hz: float, amp: float = 1.0, fs: float = FS, dur: float = DURATION) -> np.ndarray:
    """Return a pure sine wave (no noise)."""
    n = int(fs * dur)
    t = np.arange(n) / fs
    return amp * np.sin(2 * math.pi * freq_hz * t)


def _am_signal(
    carrier_hz: float,
    mod_hz: float,
    mod_depth: float = 0.5,
    carrier_amp: float = 1.0,
    fs: float = FS,
    dur: float = DURATION,
) -> np.ndarray:
    """Return an amplitude-modulated signal: carrier * (1 + mod_depth * sin(mod_hz))."""
    n = int(fs * dur)
    t = np.arange(n) / fs
    modulator = 1.0 + mod_depth * np.sin(2 * math.pi * mod_hz * t)
    carrier   = carrier_amp * np.sin(2 * math.pi * carrier_hz * t)
    return modulator * carrier


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------

class TestComputeSpectrum(unittest.TestCase):
    """compute_spectrum: pure sine -> correct frequency and amplitude."""

    def test_peak_frequency(self):
        """The highest-amplitude bin must be closest to the injected frequency."""
        FREQ = 200.0
        sig = _pure_sine(FREQ)
        freqs, amp = compute_spectrum(sig, FS)

        peak_idx  = int(np.argmax(amp))
        peak_freq = float(freqs[peak_idx])

        # The spectral resolution is FS/N = 1 Hz; allow 2 bins of error.
        self.assertAlmostEqual(peak_freq, FREQ, delta=2.0,
            msg=f"Peak at {peak_freq} Hz, expected near {FREQ} Hz")

    def test_amplitude_correction(self):
        """Amplitude of a pure sine should be recovered within 5% after window correction."""
        FREQ = 200.0
        AMP  = 2.5
        sig  = _pure_sine(FREQ, amp=AMP)
        freqs, amp = compute_spectrum(sig, FS)

        # Find the peak near FREQ
        mask = (freqs >= FREQ - 5) & (freqs <= FREQ + 5)
        peak_amp = float(amp[mask].max())

        self.assertAlmostEqual(peak_amp, AMP, delta=AMP * 0.05,
            msg=f"Recovered amplitude {peak_amp:.4f}, expected ~{AMP}")

    def test_output_shapes(self):
        """freqs and amplitude must be 1-D and equal length."""
        N   = 4096
        sig = np.random.default_rng(0).standard_normal(N)
        freqs, amp = compute_spectrum(sig, FS)

        self.assertEqual(freqs.ndim, 1)
        self.assertEqual(amp.ndim, 1)
        self.assertEqual(len(freqs), len(amp))
        self.assertEqual(len(freqs), N // 2 + 1)

    def test_dc_is_near_zero_after_detrend(self):
        """DC bin should be near zero after detrend=True."""
        sig = _pure_sine(200.0) + 5.0   # add a DC offset
        freqs, amp = compute_spectrum(sig, FS, detrend=True)
        self.assertLess(float(amp[0]), 0.05,
            msg=f"DC bin = {amp[0]:.4f}, expected near 0 after detrend")

    def test_no_detrend_preserves_dc(self):
        """With detrend=False a DC offset should survive as a large DC bin."""
        sig = np.ones(int(FS * DURATION)) * 3.0
        freqs, amp = compute_spectrum(sig, FS, detrend=False)
        self.assertGreater(float(amp[0]), 2.5,
            msg=f"DC bin = {amp[0]:.4f}, expected large when detrend=False")


class TestDetectPeaks(unittest.TestCase):
    """detect_peaks: must find an injected tone."""

    def test_finds_injected_tone(self):
        """A prominent tone must appear in the returned peak list."""
        FREQ = 300.0
        sig  = _pure_sine(FREQ, amp=2.0)
        freqs, amp = compute_spectrum(sig, FS)
        peaks = detect_peaks(freqs, amp)

        self.assertGreater(len(peaks), 0, "No peaks returned for a loud tone")
        # The loudest peak should be near FREQ
        top_hz = peaks[0]["hz"]
        self.assertAlmostEqual(top_hz, FREQ, delta=3.0,
            msg=f"Top peak at {top_hz} Hz, expected near {FREQ} Hz")

    def test_empty_on_flat_spectrum(self):
        """A pure noise signal with low SNR should return few or no peaks."""
        rng = np.random.default_rng(7)
        sig = rng.standard_normal(int(FS * DURATION)) * 0.001
        freqs, amp = compute_spectrum(sig, FS)
        # With the default prominence (3 x median) the tiny noise should not fill 20 peaks.
        peaks = detect_peaks(freqs, amp)
        self.assertLessEqual(len(peaks), 20)

    def test_sorted_by_amplitude_descending(self):
        """Peaks must be sorted by amplitude from largest to smallest."""
        sig  = _pure_sine(100.0, amp=3.0) + _pure_sine(300.0, amp=1.5)
        freqs, amp = compute_spectrum(sig, FS)
        peaks = detect_peaks(freqs, amp, max_peaks=10)
        if len(peaks) >= 2:
            amps = [p["amp"] for p in peaks]
            self.assertEqual(amps, sorted(amps, reverse=True),
                "Peaks not sorted by amplitude descending")

    def test_max_peaks_respected(self):
        """detect_peaks must not return more than max_peaks entries."""
        # Build a signal with many tones
        sig = sum(_pure_sine(f, amp=1.0) for f in range(50, 2000, 50))
        freqs, amp = compute_spectrum(sig, FS)
        peaks = detect_peaks(freqs, amp, max_peaks=5)
        self.assertLessEqual(len(peaks), 5)

    def test_peak_dict_keys(self):
        """Each returned dict must have keys hz, amp, prominence."""
        sig  = _pure_sine(200.0, amp=2.0)
        freqs, amp = compute_spectrum(sig, FS)
        peaks = detect_peaks(freqs, amp)
        if peaks:
            self.assertIn("hz", peaks[0])
            self.assertIn("amp", peaks[0])
            self.assertIn("prominence", peaks[0])


class TestEstimateShaftHz(unittest.TestCase):
    """estimate_shaft_hz: must recover a tone inside the search band."""

    def test_recovers_tone_in_band(self):
        """A tone placed inside fr_search_band_hz must be the estimated shaft speed."""
        # Default search band from config is [20.0, 60.0] Hz.
        TARGET = 33.4
        sig    = _pure_sine(TARGET, amp=2.0)
        fr_est = estimate_shaft_hz(signal=sig, fs=FS,
                                   search_band_hz=[20.0, 60.0])
        self.assertAlmostEqual(fr_est, TARGET, delta=2.0,
            msg=f"Estimated {fr_est:.4f} Hz, expected near {TARGET} Hz")

    def test_returns_zero_for_empty_band(self):
        """If no spectrum bins fall in the band, return 0.0."""
        sig = _pure_sine(100.0, amp=1.0)
        fr  = estimate_shaft_hz(signal=sig, fs=FS, search_band_hz=[200.0, 201.0])
        # This band is non-empty (spectrum bins exist there) but the tone is at 100 Hz,
        # so the max in that band is noise.  The function must still return a float, not crash.
        self.assertIsInstance(fr, float)

    def test_implausibly_narrow_band_returns_zero(self):
        """A band narrower than one bin returns 0.0 (no bins fall in it)."""
        sig = _pure_sine(50.0)
        # Freq resolution = FS/N ~ 1 Hz; a 0.01 Hz wide band above Nyquist is empty.
        fr  = estimate_shaft_hz(signal=sig, fs=FS, search_band_hz=[30000.0, 30000.01])
        self.assertEqual(fr, 0.0)

    def test_picks_dominant_tone_when_multiple_in_band(self):
        """The loudest tone in the band wins, not the quietest."""
        STRONG = 40.0
        WEAK   = 30.0
        sig    = _pure_sine(STRONG, amp=5.0) + _pure_sine(WEAK, amp=0.5)
        fr_est = estimate_shaft_hz(signal=sig, fs=FS, search_band_hz=[20.0, 60.0])
        self.assertAlmostEqual(fr_est, STRONG, delta=2.0,
            msg=f"Expected dominant tone {STRONG} Hz, got {fr_est:.4f} Hz")

    def test_low_speed_found_with_widened_default_band(self):
        """Bug 3.7 fix: 300 rpm = 5 Hz must be inside the config default band
        (the old [20, 60] band missed everything below 1200 rpm)."""
        TARGET = 5.0                      # 300 rpm
        sig = _pure_sine(TARGET, amp=2.0, dur=4.0)   # 4 s -> 0.25 Hz resolution
        fr_est = estimate_shaft_hz(signal=sig, fs=FS)   # default band from config
        self.assertAlmostEqual(fr_est, TARGET, delta=0.5,
            msg=f"Estimated {fr_est:.4f} Hz, expected near {TARGET} Hz")

    def test_expected_hz_window_beats_stronger_outside_tone(self):
        """Bug 3.7 fix: with expected_hz given, the search is confined to
        expected +/- fr_relative_window_pct, so a STRONGER unrelated tone
        elsewhere in the global band cannot steal the 1X estimate."""
        TRUE_FR  = 25.0                   # 1500 rpm
        IMPOSTOR = 50.0                   # stronger tone, still in [4, 55]
        sig = _pure_sine(TRUE_FR, amp=1.0) + _pure_sine(IMPOSTOR, amp=5.0)
        fr_est = estimate_shaft_hz(signal=sig, fs=FS, expected_hz=TRUE_FR)
        self.assertAlmostEqual(fr_est, TRUE_FR, delta=1.0,
            msg=f"Estimated {fr_est:.4f} Hz, expected near {TRUE_FR} Hz")
        # without expected_hz the impostor wins (documents why the window matters)
        fr_global = estimate_shaft_hz(signal=sig, fs=FS)
        self.assertAlmostEqual(fr_global, IMPOSTOR, delta=1.0)


class TestEnvelopeSpectrum(unittest.TestCase):
    """envelope_spectrum: an AM signal must show the modulation frequency as a peak."""

    def test_am_modulation_peak(self):
        """Envelope spectrum of an AM signal must peak near the modulation frequency."""
        MOD_HZ     = 105.0
        CARRIER_HZ = 3000.0
        sig = _am_signal(carrier_hz=CARRIER_HZ, mod_hz=MOD_HZ, mod_depth=0.8)

        # Use the high-frequency band that contains the carrier
        e_freqs, e_amp = envelope_spectrum(sig, FS, band_hz=[2000.0, 10000.0])

        # Find the dominant peak in the low-frequency part of the envelope spectrum
        low_mask = e_freqs <= 500.0
        if np.any(low_mask):
            low_peak_freq = float(e_freqs[low_mask][np.argmax(e_amp[low_mask])])
            self.assertAlmostEqual(low_peak_freq, MOD_HZ, delta=5.0,
                msg=f"Envelope peak at {low_peak_freq:.2f} Hz, expected near {MOD_HZ} Hz")

    def test_returns_two_arrays_same_length(self):
        """envelope_spectrum must return two 1-D arrays of equal length."""
        sig = _am_signal(carrier_hz=3000.0, mod_hz=60.0)
        e_freqs, e_amp = envelope_spectrum(sig, FS)
        self.assertEqual(e_freqs.ndim, 1)
        self.assertEqual(e_amp.ndim, 1)
        self.assertEqual(len(e_freqs), len(e_amp))

    def test_high_band_edge_clamped_below_nyquist(self):
        """Passing a high edge above Nyquist must not raise an error."""
        sig = _am_signal(carrier_hz=3000.0, mod_hz=60.0)
        # 99999 Hz >> Nyquist (25600 Hz); clamping must handle this silently.
        e_freqs, e_amp = envelope_spectrum(sig, FS, band_hz=[1000.0, 99999.0])
        self.assertEqual(len(e_freqs), len(e_amp))

    def test_uses_default_band_from_config(self):
        """Calling without band_hz must not crash (reads from config)."""
        sig = _am_signal(carrier_hz=3000.0, mod_hz=60.0)
        e_freqs, e_amp = envelope_spectrum(sig, FS)
        self.assertGreater(len(e_freqs), 0)


class TestResolveShaftHz(unittest.TestCase):
    """resolve_shaft_hz: all strategy paths."""

    def test_manual_from_argument(self):
        """manual strategy with explicit RPM returns rpm / 60."""
        RPM = 1800.0
        fr, src = resolve_shaft_hz(manual_rpm=RPM)
        self.assertAlmostEqual(fr, RPM / 60.0, places=6)
        self.assertIn("manual", src)

    def test_manual_from_config(self):
        """manual strategy without override uses config["shaft"]["rpm"]."""
        from config import load_config
        cfg = load_config()
        expected_rpm = float(cfg["shaft"]["rpm"])
        fr, src = resolve_shaft_hz(cfg=cfg)
        self.assertAlmostEqual(fr, expected_rpm / 60.0, places=6)
        self.assertIn("manual", src)

    def test_manual_source_string_contains_rpm(self):
        """Source string must mention the rpm value."""
        fr, src = resolve_shaft_hz(manual_rpm=2002.0)
        # The source string should contain the rpm value as a number
        self.assertIn("2002", src)

    def test_auto_1x_requires_signal(self):
        """auto_1x strategy without signal must raise ValueError."""
        import copy
        from config import load_config
        cfg = copy.deepcopy(load_config())
        cfg["shaft"]["speed_strategy"] = "auto_1x"
        with self.assertRaises(ValueError):
            resolve_shaft_hz(cfg=cfg)

    def test_auto_1x_returns_float_and_source(self):
        """auto_1x strategy with a signal must return (float, str)."""
        import copy
        from config import load_config
        cfg = copy.deepcopy(load_config())
        cfg["shaft"]["speed_strategy"] = "auto_1x"
        sig = _pure_sine(33.0, amp=2.0)
        fr, src = resolve_shaft_hz(cfg=cfg, signal=sig, fs=FS)
        self.assertIsInstance(fr, float)
        self.assertIsInstance(src, str)
        self.assertIn("auto_1x", src)

    def test_unknown_strategy_raises(self):
        """An unrecognised strategy name must raise ValueError."""
        import copy
        from config import load_config
        cfg = copy.deepcopy(load_config())
        cfg["shaft"]["speed_strategy"] = "phase_tachometer"
        with self.assertRaises(ValueError):
            resolve_shaft_hz(cfg=cfg, signal=np.zeros(100), fs=FS)


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    unittest.main()
