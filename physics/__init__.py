"""
physics package - GROUND TRUTH layer.

Modules:
  fault_frequencies.py  SINGLE SOURCE OF TRUTH: BPFO/BPFI/FTF/BSF/BDF, harmonics,
                        sidebands - imported everywhere, never re-derived.
  spectrum.py           FFT (Hz axis), Hilbert envelope, peak detect, 1X estimate.
  orbit.py              dis1/dis2 -> shaft orbit & centerline (imbalance/misalign).
  iso_levels.py         vel -> ISO 20816 A/B/C/D severity zone.
  kurtogram.py          fast kurtogram -> optimal demodulation band (Antoni 2007).
  cepstrum.py           real/power cepstrum + rahmonic series detection.
  spectral_kurtosis.py  SK(f) impulsiveness map + impulsive-band extraction.
  diagnose.py           orchestrator -> structured diagnostic report (also LABELS).
"""
