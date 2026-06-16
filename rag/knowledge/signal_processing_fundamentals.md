# Signal Processing Fundamentals for Bearing Diagnostics

## Why Signal Processing Is Needed

A raw vibration signal from a bearing contains contributions from every source on
the machine: shaft rotation, structural resonances, electrical noise, and, if a
fault is present, the repetitive impacts from the defect. The bearing fault signal
is often much weaker than the shaft and structural content. Signal processing
separates these contributions so the fault can be detected and measured.

## Sampling Theory and Nyquist

A digital recorder samples the continuous vibration signal at a fixed rate. The
sampling frequency fs must be at least twice the highest frequency of interest,
a requirement known as the Nyquist criterion. If this is violated, high-frequency
content folds back into the spectrum as false low-frequency peaks, a phenomenon
called aliasing. Real DAQ systems apply an anti-aliasing filter before sampling to
remove content above fs/2 before it can alias.

The ZHT1 campaign records at 51200 Hz, giving a usable bandwidth up to 25600 Hz.
This is high enough to capture bearing resonance excitation in the 1 to 10 kHz
range comfortably, and leaves room for the demodulation band-pass filter to operate
without edge effects.

## The FFT and the Baseband Spectrum

The Fast Fourier Transform converts a block of time-domain samples into a spectrum
that shows how much energy is present at each frequency. The result is called the
baseband spectrum or the direct spectrum. Peaks in the baseband spectrum at
multiples of the shaft frequency (1X, 2X, 3X and so on) indicate shaft-related
conditions such as unbalance, misalignment, or mechanical looseness. Bearing fault
frequencies are generally not strong in the baseband spectrum because the impact
energy is spread across a wide resonance band rather than concentrated at one
frequency. The baseband spectrum is most useful for shaft diagnostics and for
confirming the shaft speed via the 1X peak.

Amplitude correction is required for a physically meaningful spectrum. The FFT
output is divided by the sum of the window function to correct for the window's
amplitude effect, and all bins except DC and Nyquist are doubled to recover the
one-sided amplitude. A unit sine wave should then recover an amplitude of
approximately 1.0.

## Windowing and Spectral Leakage

If the signal does not contain an exact integer number of cycles in the analysis
block, the FFT assumes the block repeats periodically, producing a discontinuity
at the edges. This leaks energy from a real peak into adjacent bins, smearing the
spectrum. Windowing applies a tapering function (such as Hanning) to the time
block before the FFT, reducing the side lobes at the cost of slightly broadening
the main lobe. Frequency resolution depends on the block length: a longer block
gives finer resolution (Hz per bin = fs / N) but requires a longer recording.

## Time-Domain Metrics

Several scalar metrics computed directly from the time-domain signal give a quick
indication of machine condition before any spectral analysis.

RMS (root mean square) is the square root of the mean of the squared signal. For a
velocity signal it is proportional to vibration energy and is what ISO 20816
specifies for severity assessment. A rising RMS trend over time is an early warning
of deteriorating machine condition.

Peak level is the highest instantaneous amplitude. It is sensitive to shock events.

Crest factor is the ratio of peak to RMS. A healthy bearing in a clean signal has
a crest factor around 3 to 5. A bearing with an incipient defect producing sharp
impacts will have a higher crest factor, sometimes 6 to 10 or more, because the
peaks grow before the RMS rises significantly. As the fault becomes severe and
broadband noise grows, the crest factor may actually fall again even as overall
vibration increases.

Kurtosis is the normalized fourth statistical moment of the signal. A Gaussian
noise signal has a kurtosis of 3. A signal containing sharp, repetitive impacts,
such as a bearing defect, has a kurtosis well above 3 because the impacts produce
extreme values far from the mean. Kurtosis above about 4 is used as an early
indicator of impulsive content, and it is the statistical basis of the kurtogram.

## Envelope Analysis

Envelope analysis, also called amplitude demodulation, is the most effective
technique for detecting bearing faults. The reason is that a bearing defect
produces short, sharp impacts that excite structural resonances of the machine at
frequencies much higher than the fault repetition rate itself. The fault frequency
shows up not as a large peak at its own frequency in the baseband spectrum, but as
a modulation (a pulsing amplitude) of the high-frequency resonance ringing. Envelope
analysis extracts this modulation.

The procedure has four steps.

First, a band-pass filter isolates the resonance band where the impact energy is
concentrated. A Butterworth filter applied in both directions (forward and reverse,
known as zero-phase or filtfilt filtering) is used to avoid phase distortion. The
filter cutoff frequencies bracket the resonance band and must be chosen to stay
well below the Nyquist frequency to avoid edge effects; PRISM clamps the upper
cutoff to 99 percent of the Nyquist frequency for safety.

Second, the Hilbert transform converts the filtered signal into its analytic
representation, a complex signal whose magnitude at every sample is the
instantaneous amplitude of the bandpass signal. Taking the absolute value of this
analytic signal gives the envelope, a slowly varying signal whose ups and downs
follow the amplitude modulation of the resonance.

Third, the mean of the envelope is subtracted (de-meaning) so that the envelope
oscillates around zero. This removes the DC component that would otherwise dominate
the spectrum.

Fourth, the FFT of the de-meaned envelope gives the envelope spectrum. Peaks in
the envelope spectrum at the bearing fault frequencies and their harmonics are
direct evidence of repetitive impacts at those rates, that is, of a bearing defect.

The choice of band-pass filter center frequency and bandwidth is critical. If the
filter misses the excited resonance, the envelope will be mostly noise and the
fault will not be visible. This is where the kurtogram helps.

## The 1X Shaft Frequency Estimate

PRISM estimates the shaft rotational frequency from the baseband spectrum by
searching for the strongest peak in a frequency band centered on the manually
entered RPM. This cross-check confirms that the physically measured shaft speed
agrees with the manually specified one, and it provides an independent estimate
that guards against operator error. The search band is set in the configuration
and is centered on an rpm-relative window of plus or minus 20 percent around the
expected 1X frequency, so that at 1500 rpm the search covers 20 to 30 Hz.

## ISO 20816 Vibration Severity

ISO 20816 defines vibration severity zones based on the broadband RMS of the
velocity signal measured over the 10 to 1000 Hz band. Zone A is typical of new
machines in good condition. Zone B is acceptable for long-term operation. Zone C
calls for investigation and remedial action in the near term. Zone D is
unacceptable and typically triggers immediate shutdown. The zone thresholds depend
on the machine class and mounting; the values used by PRISM for the ZHT1 are
stored in the configuration.

It is important to understand that the ISO zone and the bearing fault verdict are
independent assessments. A bearing can be physically healthy (no fault frequency
confirmed) but in ISO zone D because of a structural resonance or misalignment
that raises overall vibration. Conversely, an incipient bearing fault might be
detectable in the envelope spectrum while overall velocity is still in zone A or B.
Both the bearing verdict and the ISO zone are always reported separately.
