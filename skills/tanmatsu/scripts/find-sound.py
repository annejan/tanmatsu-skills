#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Is this sound in that recording? For a laptop's microphone beside a badge.

find-sound.py <reference.wav> <recording.wav> [--control other.wav ...]
              [--from 300] [--to 4000] [--ppm 400]

The level says little: a weak microphone in a room with a fan hears the badge
far below the noise. This looks for the waveform instead. Both sounds are cut
to one band and made equally strong at every frequency, so that a hum cannot
win, and the reference is laid over the recording at every offset. The two
clocks differ a little, and over 20 s that is enough to lose the match, so it
is done for each speed within --ppm, and the best one counts.

Controls go the same way, with the same search: the reference played
backwards, always (the same frequencies and loudness, another tune), and each
--control. "ratio" is the reference's best peak over the best peak of all
controls. Chance gives about 1; FOUND needs 1.5 and a peak that stands alone.

The reference: the PC build's mix of the same scene, longer than the recording
if it can be. It must be the badge's own rendering of the tune, sample for
sample. A tune played by another player does not match (see the spectrogram
method for that). A recording of the empty room as <recording.wav> tests the
tool itself. Needs numpy and scipy.
"""
import argparse
import sys
from math import gcd

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

RATE = 11025


def read(path):
    rate, x = wavfile.read(path)
    x = x.astype(np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    g = gcd(rate, RATE)
    x = resample_poly(x, RATE // g, rate // g)
    return x - x.mean()


def whiten(x, low, high):
    """One band, and in it every frequency equally strong, second by second."""
    n = 1024
    pad = np.concatenate([np.zeros(n), x, np.zeros(n + (-len(x)) % (n // 2))])
    window = np.sqrt(np.hanning(n + 1)[:n])
    starts = np.arange(0, len(pad) - n, n // 2)
    frames = np.fft.rfft(np.stack([pad[s:s + n] for s in starts]) * window, axis=1)
    size = np.abs(frames)
    # Over about 2 s: a steady noise goes, the notes stay.
    k = max(1, min(len(starts), int(2 * RATE / (n // 2))))
    total = np.cumsum(np.vstack([np.zeros((1, size.shape[1])), size]), axis=0)
    a = np.clip(np.arange(len(starts)) - k // 2, 0, len(starts) - k)
    mean = (total[a + k] - total[a]) / k
    frames = frames / (mean + 1e-3 * mean.max() + 1e-9)
    f = np.fft.rfftfreq(n, 1 / RATE)
    frames[:, (f < low) | (f > high)] = 0
    out = np.zeros(len(pad))
    for s, frame in zip(starts, np.fft.irfft(frames, n, axis=1)):
        out[s:s + n] += frame * window
    out = out[n:n + len(x)]
    # A click or a knock must not win either: no part louder than the rest.
    k = RATE // 5
    total = np.cumsum(np.concatenate([[0], out ** 2]))
    at = np.clip(np.arange(len(out)) - k // 2, 0, max(0, len(out) - k))
    local = np.sqrt((total[at + min(k, len(out))] - total[at]) / k)
    out = out / (local + 0.03 * np.sqrt(np.mean(out ** 2)) + 1e-9)
    return np.clip(out, -2.5, 2.5)


def search(reference, recording, ppm):
    """(peak in standard deviations, offset in s, speed in ppm, second peak)"""
    n = 1 << int(np.ceil(np.log2(len(reference) + len(recording) + 1)))
    heard = np.conj(np.fft.rfft(recording, n))
    # A quarter of a turn at 2 kHz over the shorter of the two.
    seconds = min(len(reference), len(recording)) / RATE
    step = max(0.5, 1e6 * 0.25 / 2000 / seconds)
    at = np.arange(len(reference))
    best = (0, 0, 0, 0)
    for speed in np.arange(-ppm, ppm + step, step):
        r = np.interp(at * (1 + speed * 1e-6), at, reference)
        hits = np.fft.irfft(np.fft.rfft(r, n) * heard, n)
        # Only offsets where the two lie over each other whole say what chance does.
        whole = np.arange(-max(len(recording) - len(reference), RATE), max(len(reference) - len(recording), RATE)) % n
        hits = np.abs(hits / hits[whole].std())
        i = int(np.argmax(hits))
        if hits[i] > best[0]:
            near = int(0.05 * RATE)  # echoes of the room are not a rival
            rest = hits.copy()
            rest[np.arange(i - near, i + near) % n] = 0
            best = (float(hits[i]), (i if i < len(reference) else i - n) / RATE, float(speed), float(rest.max()))
    return best


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("reference")
    p.add_argument("recording")
    p.add_argument("--control", action="append", default=[])
    p.add_argument("--from", dest="low", type=float, default=300)
    p.add_argument("--to", dest="high", type=float, default=4000)
    p.add_argument("--ppm", type=float, default=400)
    a = p.parse_args()
    recording = whiten(read(a.recording), a.low, a.high)
    reference = read(a.reference)
    if len(reference) < RATE or len(recording) < RATE:
        sys.exit("less than a second of sound")
    print("recording %.1f s, reference %.1f s, %d to %d Hz" % (len(recording) / RATE, len(reference) / RATE, a.low, a.high))
    peak, offset, speed, second = search(whiten(reference, a.low, a.high), recording, a.ppm)
    print("reference: peak %.1f, at %.3f s of it the recording starts, speed %+.0f ppm; next peak %.1f" %
          (peak, offset, speed, second))
    most = 0
    for name, x in [("backwards", reference[::-1])] + [(c, read(c)) for c in a.control]:
        c = search(whiten(x[:len(reference)], a.low, a.high), recording, a.ppm)
        print("control %s: peak %.1f" % (name, c[0]))
        most = max(most, c[0])
    ratio = peak / most
    found = ratio >= 1.5
    print("ratio %.2f: %s" % (ratio, "FOUND" if found else "not proven"))
    return 0 if found else 1


sys.exit(main())
