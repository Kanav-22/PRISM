# Data Acquisition and Instrumentation

## The OROS DAQ System

The ZHT1 bench uses an OROS data acquisition system with NVGate software for
recording vibration signals. OROS systems are multichannel DAQ platforms designed
for noise and vibration measurement. NVGate is the analysis and recording software
that configures the channels, sets the sampling rate, and exports recordings.

Recordings are exported as OROS .txt files, a tab-separated text format with a
header section followed by the time-series data. The header contains metadata
including the sampling frequency, channel names, channel units, and a declared
point count. PRISM's loader reads the sampling frequency from the header but
counts the actual data rows in the file rather than trusting the declared point
count, because the header's Number_of_points field pre-writes an expected count
that is routinely incorrect.

The header and footer of OROS files may contain non-ASCII characters, including
a squared unit symbol in the unit line. PRISM opens all OROS files with latin-1
encoding and replaces undecodable bytes rather than failing.

## Sampling Rate

The ZHT1 campaign records at 51200 Hz. This rate was chosen to give a usable
bandwidth up to 25600 Hz, well above the bearing resonance excitation range of
1 to 10 kHz where fault-related content concentrates. The model sampling rate is
also set to 51200 Hz, so recordings from this campaign require no resampling
before the model processes them.

An earlier batch of defective recordings was inadvertently taken at 25600 Hz
instead of 51200 Hz, creating a perfect confound between class label and sampling
rate. Those recordings were discarded and replaced with a fresh campaign at the
correct rate. All current recordings in the dataset are uniformly at 51200 Hz.

## Channel Configuration and Routing

The ZHT1 bench has five recorded channels. Channel routing is defined entirely in
the system configuration file and is never hardcoded in the analysis code.

The accelerometer channel (acc) carries the casing acceleration signal in metres
per second squared. This channel is used for envelope analysis, the FFT, and as
the model input. It is the primary bearing diagnostic channel.

The velocity channel (vel) carries casing velocity in metres per second, derived
by integrating the accelerometer signal or from a separate velocity sensor. This
channel is used for ISO 20816 severity assessment.

The displacement channels (dis1 and dis2) carry shaft displacement from two
eddy-current proximity probes mounted at 90 degrees to each other. These are used
for the shaft orbit plot.

The synchronisation channel (Ext. sync. 2) carries a once-per-revolution pulse
used for phase reference. It is recorded but not currently used in the automated
analysis pipeline.

At startup the physics engine verifies that the channel names in the loaded file
match the names defined in the configuration, and that the units of each channel
match the expected units. If there is a mismatch the system fails loudly with the
actual header names and units.

## Accelerometer Types and Mounting

Accelerometers for machinery vibration monitoring are typically piezoelectric
sensors that generate a charge proportional to the acceleration they experience.
Integrated circuit piezoelectric (ICP or IEPE) types include a built-in amplifier
and require a constant current power supply from the DAQ input.

Mounting affects the frequency response. A stud-mounted accelerometer has the
highest resonance frequency and is used when high-frequency content is important,
as it is for bearing fault detection. Magnet mounting is convenient but reduces
the usable frequency range.

For the ZHT1 bench, the accelerometer is mounted on the bearing pedestal housing
to maximize sensitivity to bearing-generated vibration.

## File Format Details

Each OROS .txt export has a header section with one metadata item per line in
key-tab-value format, followed by a line of channel names, a line of units, and
then the tab-separated numerical data rows. PRISM's loader isolates the data section
by detecting the transition from header to numeric content, copies only the data rows
into a buffer, and parses them with pandas.

The actual number of data rows in the file determines the sample count and
recording duration used by all downstream processing.

## DAQ Export and File Naming

For the watcher-based live monitoring path to function correctly, each exported
file must have the shaft speed encoded in its filename. PRISM extracts the speed
using a regular expression that matches patterns of the form 1500r, 1500rpm,
or 1500R in the filename. Files whose names do not contain a recognisable speed
are refused by the watcher with a logged warning rather than processed with a
wrong speed assumption.

The recommended filename template for NVGate exports is:
condition_speedRrpm_loadN.txt, for example healthy_1500r_load1.txt or
defective_1800rpm_load2.txt. Both the r and rpm suffixes are recognised.
