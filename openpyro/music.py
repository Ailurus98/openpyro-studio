"""Basic transient and pulse analysis using Blender's own decoder and NumPy."""

import aud
import numpy as np


def analyze(path, fps):
    snd = aud.Sound.file(str(path))
    # File-backed Audaspace sounds report their length in sample frames in 4.5.
    seconds = snd.length / snd.specs[0]
    if seconds > 21600 / fps or seconds < 0.1:
        raise ValueError("Audio duration must fit the project timeline")
    rate, hop, window = 11025, 256, 512
    samples = snd.rechannel(aud.CHANNELS_MONO).resample(rate, False).data().reshape(-1)
    if len(samples) < window:
        raise ValueError("Audio is too short to analyze")
    frames = np.lib.stride_tricks.sliding_window_view(samples, window)[::hop]
    envelope = []
    previous = np.zeros(window // 2 + 1)
    hann = np.hanning(window)
    for i in range(0, len(frames), 256):
        spec = np.log1p(np.abs(np.fft.rfft(frames[i : i + 256] * hann)))
        delta = np.diff(spec, axis=0, prepend=previous[None, :])
        envelope.extend(np.maximum(delta, 0).mean(axis=1))
        previous = spec[-1]
    flux = np.asarray(envelope)
    avg = np.convolve(flux, np.ones(17) / 17, "full")[8 : 8 + len(flux)]
    peaks = []
    for i in range(1, len(flux) - 1):
        if flux[i] > max(0.001, avg[i] * 1.45, flux[i - 1]) and flux[i] >= flux[i + 1]:
            if not peaks or i - peaks[-1] >= 4:
                peaks.append(i)

    def to_frames(positions):
        return sorted(
            set(min(21600, 1 + round(float(i) * hop * fps / rate)) for i in positions)
        )

    onsets = to_frames(peaks)
    beats, sections, bpm = [], [], 0.0
    if len(peaks) >= 3:
        lo, hi = (
            round(rate / hop * 60 / 180),
            min(len(flux) - 1, round(rate / hop * 60 / 65)),
        )
        if hi >= lo:
            lag = max(
                range(lo, hi + 1),
                key=lambda l: np.dot(flux[l:], flux[:-l]) / (len(flux) - l),
            )
            bpm = round(60 * rate / (hop * lag), 2)
            offset = max(range(lag), key=lambda j: flux[j::lag].mean())
            beats = to_frames(range(offset, len(flux), lag))
            # Mark large changes in average energy between four-bar windows.
            size = lag * 16
            levels = [
                np.mean(np.abs(samples[i * hop : (i + size) * hop]))
                for i in range(0, len(flux), size)
            ]
            sections = to_frames(
                [0]
                + [
                    i * size
                    for i in range(1, len(levels))
                    if abs(np.log((levels[i] + 0.0001) / (levels[i - 1] + 0.0001)))
                    > 0.4
                ]
            )
    return dict(bpm=bpm, beats=beats, onsets=onsets, sections=sections)
