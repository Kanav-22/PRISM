# Advanced Signal Processing Techniques for Bearing Diagnostics

## The Kurtogram

The kurtogram is a tool for selecting the optimal band-pass filter for envelope
analysis. Its central insight is that the filter band which produces the most
impulsive (highest kurtosis) envelope is the band where the bearing impact energy
is most concentrated. Choosing that band before computing the envelope spectrum
maximises the signal-to-noise ratio of the fault detection.

The kurtogram works by splitting the signal into many frequency bands at multiple
resolution levels, computing the kurtosis of the envelope of each band, and
displaying the result as a map with frequency on the horizontal axis and resolution
level on the vertical axis. The cell with the highest kurtosis identifies the
optimal center frequency and bandwidth for the envelope filter.

A practical complication is that record-boundary discontinuities, present whenever
the signal is not periodic within the analysis window, can fake very high kurtosis
in narrow bands. PRISM guards against this by trimming a small fraction of each
band envelope from both ends before computing kurtosis, controlled by a
configuration parameter called edge_trim_frac.

On a healthy bearing the kurtogram will typically show elevated kurtosis in one or
more bands related to structural resonances of the test bench. On a defective
bearing the optimal band should shift to the resonance most strongly excited by the
bearing impacts, and the kurtosis in that band should rise.

## Spectral Kurtosis

Spectral kurtosis extends the kurtosis concept to individual frequency bins rather
than broad bands. It is estimated from the Short-Time Fourier Transform (STFT) of
the signal, which computes a series of short overlapping FFTs and produces a
time-frequency map. For each frequency bin, spectral kurtosis is the kurtosis of
the instantaneous power across time frames. A bin whose power spikes impulsively
(as when a bearing defect fires a resonance at that frequency) will have high
spectral kurtosis, while a bin carrying steady narrowband tones or stationary
noise will have spectral kurtosis near zero or negative.

Negative spectral kurtosis indicates that the power in a bin varies less than
Gaussian noise, which can occur in frequency ranges dominated by steady sinusoidal
tones such as shaft harmonics. This is actually a useful diagnostic signature:
very negative spectral kurtosis at shaft harmonic frequencies and near-zero or
positive values elsewhere is consistent with a clean machine.

## Cepstrum Analysis

The cepstrum is the inverse Fourier transform of the logarithm of the power
spectrum. Its horizontal axis, called quefrency (a deliberate anagram of
frequency), has units of time, and peaks in the cepstrum at a quefrency of T
indicate periodicity in the spectrum at a spacing of 1/T Hz. Because bearing fault
harmonics and sidebands create regular patterns in the spectrum, the cepstrum
condenses them into single peaks at the corresponding periods.

The power cepstrum is used most often in bearing analysis. A peak in the power
cepstrum at quefrency T means the spectrum has a family of components spaced 1/T
Hz apart. For an outer-race fault at BPFO, the cepstrum would show a peak at
1/BPFO seconds, corresponding to the harmonic series of the fault. For an
inner-race fault with sidebands spaced at shaft frequency, the cepstrum would show
peaks at 1/(shaft frequency) as well.

Confirming a cepstral peak as a genuine rahmonic series (the cepstrum equivalent
of a harmonic series) requires the peak and at least one of its rahmonics to be
present above a prominence threshold. PRISM uses a stricter prominence threshold
for the cepstrum than for the direct spectrum because the quefrency axis has many
more bins that can produce coincidental peaks by chance.

## The Short-Time Fourier Transform and Spectrograms

The STFT divides the signal into short, overlapping windows and computes the FFT
of each. The result is a time-frequency map (a spectrogram) showing how the
spectral content evolves over time. For a steady-speed recording the spectrogram
should show stable horizontal bands at shaft harmonics. Transient events such as
bearing impacts appear as brief vertical streaks of energy spanning a wide
frequency range. A spectrogram is useful for spotting non-stationary events and
for confirming that a recording really was taken at constant speed.

## Resampling and Anti-Alias Filtering

When a recording is acquired at a sampling rate different from the model's required
rate, it is resampled. Downsampling must be preceded by low-pass filtering to
prevent aliasing of content above the new Nyquist frequency. PRISM uses polyphase
resampling with exact rational ratios derived from the greatest common divisor of
the source and target rates, which avoids accumulated rounding errors. A recording
at 51200 Hz passed to the model at 51200 Hz is a no-op, which is the case for the
current ZHT1 dataset.

## Choosing the Right Tool for Each Question

Baseband FFT is the first look at any recording. Use it to confirm shaft speed,
identify shaft-order problems, and check for strong discrete tones.

Envelope spectrum is the primary bearing fault detection tool. The band selection
from the kurtogram tells you where to filter before demodulating.

Kurtogram guides the envelope filter band selection. Always check it before
computing the envelope spectrum on an unfamiliar recording.

Spectral kurtosis gives fine-frequency-resolution impulsiveness and complements
the kurtogram.

Cepstrum cross-checks for periodic families and is especially useful when the
spectrum is crowded with harmonics.

Orbit plots from the displacement probes assess shaft motion for unbalance,
misalignment, and rub, which are not bearing faults but often coexist with them.
