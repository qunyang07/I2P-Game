"""Compose and render the looping background music into assets/audio/bgm.wav.

A 24-bar piece in B minor for strings, harp, piano, bass and soft drums.
Edit the score below, then run: python tools/make_music.py
Only the standard library is needed. Rendering takes under a minute.
"""

import sys
import wave
from array import array
from functools import lru_cache
from math import exp, sin, tau
from pathlib import Path
from random import Random

RATE = 32000
BEAT = 60 / 96
BARS = 24
LENGTH = round(BARS * 4 * BEAT * RATE)
PEAK = 0.85
TABLE = 4096
OUTPUT = Path(__file__).resolve().parent.parent / 'assets' / 'audio' / 'bgm.wav'

# One chord per bar: bass note, then the four voices shared by strings and harp.
CHORDS = {
    'Bm': ('B1', ('B2', 'F#3', 'B3', 'D4')),
    'G': ('G1', ('G2', 'D3', 'B3', 'D4')),
    'D': ('D2', ('D3', 'A3', 'D4', 'F#4')),
    'A': ('A1', ('A2', 'E3', 'A3', 'C#4')),
    'Em': ('E2', ('E3', 'B3', 'E4', 'G4')),
    'F#m': ('F#1', ('F#2', 'C#3', 'A3', 'C#4')),
    'F#': ('F#1', ('F#2', 'C#3', 'A#3', 'C#4')),
}
PROGRESSION = (
    'Bm G D A Bm G D A '      # Quiet opening
    'Em G Bm F#m Em G A A '   # Strings take the melody
    'G A Bm D G A Bm F#'      # Full ensemble, leading back to the start
).split()

# Each bar is a run of note:beats. A dot is a rest.
MELODY = '''
F#5:1.5 E5:.5 D5:1 B4:1 | D5:1.5 E5:.5 D5:1 B4:1 | A4:1 D5:1 F#5:1 E5:1 | E5:3 C#5:1
F#5:1.5 G5:.5 F#5:1 D5:1 | B5:1.5 A5:.5 G5:2 | F#5:1 E5:1 D5:1 A4:1 | C#5:2 E5:2
G5:2 F#5:1 E5:1 | D5:2 B4:1 D5:1 | F#5:3 E5:1 | C#5:3 A4:1
B4:1 E5:1 G5:2 | A5:1 G5:1 D5:2 | E5:2 C#5:2 | E5:1 C#5:1 A5:2
B5:2 A5:1 G5:1 | A5:2 E5:1 C#5:1 | D5:1 F#5:1 B5:2 | A5:3 F#5:1
G5:1.5 F#5:.5 D5:2 | E5:2 A5:2 | F#5:3 .:1 | C#5:2 A#4:2
'''
STEPS = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def pitch(name):
    semitone = STEPS[name[0]] + ('#' in name) + 12 * (int(name[-1]) + 1)
    return 440 * 2 ** ((semitone - 69) / 12)


@lru_cache(maxsize=None)
def table(harmonics):
    return tuple(sum(level * sin(tau * i * (n + 1) / TABLE) for n, level in enumerate(harmonics))
                 for i in range(TABLE))


def harmonics(frequency, count, slope):
    """A soft harmonic series that never reaches the aliasing range."""
    return tuple(1 / n ** slope for n in range(1, count + 1) if n * frequency < RATE * 0.42)


@lru_cache(maxsize=None)
def bowed(frequency, seconds, bright):
    """Three detuned strings with a slow attack, gentle vibrato and a long release."""
    wave_table = table(harmonics(frequency, 9 if bright else 6, 1.5 if bright else 1.9))
    attack, release = (0.12, 0.35) if bright else (0.55, 0.9)
    count = int((seconds + release) * RATE)
    envelope = []
    for i in range(count):
        t = i / RATE
        rise = min(1, t / attack)
        fall = min(1, max(0, (seconds + release - t) / release))
        envelope.append(rise * rise * (3 - 2 * rise) * fall * fall / 3)
    out = [0.0] * count
    mask = TABLE - 1
    for index, detune in enumerate((0.9975, 1.0, 1.0028)):
        phase, step = index * 1500.0, frequency * detune * TABLE / RATE
        depth = step * (0.0045 if bright else 0.0015)
        for start in range(0, count, 64):  # Vibrato moves slowly enough to update in blocks.
            bend = step + depth * sin(tau * (4.6 + index * 0.35) * start / RATE + index)
            for i in range(start, min(start + 64, count)):
                out[i] += wave_table[int(phase) & mask] * envelope[i]
                phase += bend
    return out


@lru_cache(maxsize=None)
def struck(frequency, seconds, decay, bright):
    """A piano or harp tone: the overtones fade sooner than the fundamental."""
    dull = table(harmonics(frequency, 3, 2.2))
    sharp = table(harmonics(frequency, 10, 1.25 if bright else 1.6))
    count = int(seconds * RATE)
    mask, step, phase = TABLE - 1, frequency * TABLE / RATE, 0.0
    slow, fast = exp(-decay / RATE), exp(-decay * 4.5 / RATE)
    body, edge, out = 0.7, 0.45 if bright else 0.3, []
    for i in range(count):
        position = int(phase) & mask
        out.append((dull[position] * body + sharp[position] * edge) * min(1, i / 90)
                   * min(1, (count - i) / 1600))
        phase += step
        body *= slow
        edge *= fast
    return out


@lru_cache(maxsize=None)
def drum(kind, take):
    rng = Random(take * 31 + len(kind))
    out, phase, low, previous = [], 0.0, 0.0, 0.0
    seconds = {'low': 0.75, 'tom': 0.45, 'shaker': 0.09, 'brush': 0.22}[kind]
    for i in range(int(seconds * RATE)):
        t = i / RATE
        grit = rng.uniform(-1, 1)
        if kind in ('low', 'tom'):
            base, sweep, decay = (46, 62, 6) if kind == 'low' else (88, 60, 10)
            phase += (base + sweep * exp(-t * 28)) / RATE
            low += (grit - low) * 0.09
            value = sin(tau * phase) * exp(-decay * t) + low * exp(-34 * t) * 1.3
        else:
            low += (grit - low) * (0.55 if kind == 'shaker' else 0.32)
            value = (low - previous) * exp(-(48 if kind == 'shaker' else 19) * t)
            previous = low
        out.append(value * min(1, i / 60) * min(1, (seconds - t) * 60))
    return out


class Mix:
    def __init__(self):
        self.dry = [array('d', bytes(8 * LENGTH)) for _ in range(2)]
        self.wet = array('d', bytes(8 * LENGTH))

    def add(self, samples, beat, volume, pan=0.0, room=0.3):
        """Place a sound. Tails past the last bar wrap onto the first."""
        start = round(beat * BEAT * RATE) % LENGTH
        gains = volume * (1 - max(0, pan)), volume * (1 + min(0, pan))
        send = volume * room
        left, right = self.dry
        wet, position = self.wet, start
        for value in samples:
            left[position] += value * gains[0]
            right[position] += value * gains[1]
            wet[position] += value * send
            position += 1
            if position == LENGTH:
                position = 0


def reverb(source, delays):
    """Four damped echoes and two diffusers. A second lap settles the loop's own tail."""
    combs = [([0.0] * delay, 0.0) for delay in delays]
    laps = 2
    total = array('d', bytes(8 * LENGTH))
    for line, state in combs:
        size, position = len(line), 0
        for lap in range(laps):
            keep = lap == laps - 1
            for i, value in enumerate(source):
                echo = line[position]
                state += (echo - state) * 0.55
                line[position] = value + state * 0.8
                position += 1
                if position == size:
                    position = 0
                if keep:
                    total[i] += echo * 0.25
    for size in (371, 113):
        line, position = [0.0] * size, 0
        source_copy = total
        total = array('d', bytes(8 * LENGTH))
        for lap in range(laps):
            for i, value in enumerate(source_copy):
                echo = line[position]
                mixed = value + echo * 0.5
                line[position] = mixed
                total[i] = echo - mixed * 0.5
                position += 1
                if position == size:
                    position = 0
    return total


def perform(mix):
    rng = Random(7)

    def feel(beat):
        return beat + rng.uniform(-0.012, 0.012)  # Loose timing keeps it human.

    melody = [bar.split() for bar in MELODY.replace('\n', '|').split('|') if bar.strip()]
    assert len(melody) == len(PROGRESSION) == BARS
    for bar, name in enumerate(PROGRESSION):
        at, section = bar * 4, bar // 8
        bass, voices = CHORDS[name]
        lift = (0.8, 0.95, 1.15)[section]
        for i, note in enumerate(voices):
            mix.add(bowed(pitch(note), 4 * BEAT, False), at, 0.095 * lift, (-0.5, 0.35, -0.2, 0.5)[i], 0.45)

        # Harp: a rolling eighth-note figure over two octaves.
        notes = [pitch(note) for note in voices]
        figure = (0, 1, 2, 3, 4, 3, 2, 1) if bar % 2 == 0 else (0, 2, 1, 3, 4, 2, 3, 1)
        for i, step in enumerate(figure):
            tone = notes[step] * 2 if step < 4 else notes[1] * 4
            loud = (0.12 if i % 4 == 0 else 0.085) * (0.9 if section == 0 else 1)
            mix.add(struck(tone, 1.5, 3.2, False), feel(at + i / 2), loud, 0.4 if i % 2 else -0.3, 0.5)

        # Bass waits until the second phrase.
        if bar >= 4:
            root = pitch(bass) * (2 if pitch(bass) < 50 else 1)
            pattern = ((0, 2.5), (2.5, 1.5)) if section < 2 else ((0, 1.5), (1.5, 1), (2.5, 1.5))
            for beat, beats in pattern:
                mix.add(struck(root, beats * BEAT + 0.15, 1.5, False), at + beat, 0.27 * lift, 0, 0.08)

        beat = 0.0
        for item in melody[bar]:
            note, beats = item.split(':')
            beats = float(beats)
            if note != '.':
                tone = pitch(note)
                if section != 1:
                    mix.add(struck(tone, beats * BEAT + 1.3, 1.9, True), feel(at + beat),
                            0.25 if section == 0 else 0.2, 0.1, 0.45)
                if section:
                    mix.add(bowed(tone, beats * BEAT * 0.96, True), at + beat,
                            0.15 if section == 1 else 0.14, -0.15, 0.5)
                if section == 2:
                    mix.add(bowed(tone / 2, beats * BEAT * 0.96, True), at + beat, 0.08, 0.3, 0.5)
            beat += beats
        assert beat == 4, (bar, beat)

        # Drums enter gradually and drop away for the loop back to the opening.
        if bar >= 4:
            for i in range(8):
                mix.add(drum('shaker', i % 4), feel(at + i / 2), (0.2 if i % 2 else 0.11) * lift, 0.35, 0.12)
        if section >= 1:
            for beat, loud in ((0, 0.4), (2.5, 0.25)):
                mix.add(drum('low', 0), at + beat, loud * lift, 0, 0.2)
            for beat in (1, 3):
                mix.add(drum('brush', bar % 3), feel(at + beat), 0.4 * lift, -0.15, 0.3)
        if section == 2 and bar % 2:
            for beat, loud in ((3, 0.2), (3.25, 0.15), (3.5, 0.27)):
                mix.add(drum('tom', 1), feel(at + beat), loud, 0.3 - (beat - 3), 0.3)


def main():
    mix = Mix()
    perform(mix)
    channels = [array('d', (dry + wet for dry, wet in zip(side, reverb(mix.wet, delays))))
                for side, delays in zip(mix.dry, ((1187, 1319, 1433, 1553), (1213, 1361, 1459, 1597)))]
    loudest = max(max(map(abs, side)) for side in channels)
    scale = PEAK * 32767 / loudest
    samples = array('h', bytes(4 * LENGTH))
    for index, side in enumerate(channels):
        samples[index::2] = array('h', (round(value * scale) for value in side))
    if sys.byteorder == 'big':
        samples.byteswap()
    with wave.open(str(OUTPUT), 'wb') as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(samples.tobytes())
    print(f'{OUTPUT.name}: {LENGTH / RATE:.1f} s')


if __name__ == '__main__':
    main()
