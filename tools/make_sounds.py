"""Synthesize the game's sound effects into assets/audio/sfx.

Natural materials (wood, glass, bells, brass and fire) that sit
with the orchestral background music. Pitches stay in D major / B minor like the
track. Edit a recipe below, then run: python tools/make_sounds.py [name ...]
Only the standard library is needed. The dog bark, bark.wav, is a recording and is
not made here.
"""

import sys
import wave
from array import array
from math import exp, pi, sin, tanh, tau
from pathlib import Path
from random import Random

RATE = 32000
PEAK = 0.8
OUTPUT = Path(__file__).resolve().parent.parent / 'assets' / 'audio' / 'sfx'


# --- Building blocks. Each returns (start in seconds, samples). ---

def modes(start, length, partials, volume=1.0, attack=0.001):
    """Struck objects ring at several frequencies: (Hz, loudness, decay per second)."""
    out = [0.0] * int(length * RATE)
    for frequency, level, decay in partials:
        if frequency > RATE * 0.45:
            continue
        step, fall, amplitude, phase = tau * frequency / RATE, exp(-decay / RATE), level * volume, 0.0
        for i in range(len(out)):
            out[i] += sin(phase) * amplitude
            phase += step
            amplitude *= fall
    rise = max(1, int(attack * RATE))
    for i in range(min(rise, len(out))):
        out[i] *= i / rise
    return start, out


def bell(start, pitch, length=0.7, volume=1.0):
    return modes(start, length, ((pitch, 1, 6), (pitch * 2.0, 0.45, 9), (pitch * 3.01, 0.2, 14),
                                 (pitch * 4.2, 0.12, 22)), volume)


def thump(start, low, high, length, volume=1.0, decay=9.0):
    """A drum skin or an impact: a sine that falls quickly to its resting pitch."""
    out, phase = [], 0.0
    for i in range(int(length * RATE)):
        t = i / RATE
        phase += tau * (low + (high - low) * exp(-t * 30)) / RATE
        out.append(sin(phase) * exp(-decay * t) * volume * min(1, i / 40))
    return start, out


def air(start, length, low, high, *, volume=1.0, band=0.6, attack=0.003, fade=2.0, seed=1):
    """Noise through a sweeping band-pass filter: wind, dust, cloth, fire or debris."""
    rng = Random(seed)
    out, low_state, band_state = [], 0.0, 0.0
    count = int(length * RATE)
    for i in range(count):
        t = i / count
        cutoff = 2 * sin(pi * min(low * (high / low) ** t, RATE * 0.16) / RATE)
        low_state += cutoff * band_state
        band_state += cutoff * (rng.uniform(-1, 1) - low_state - band * band_state)
        out.append(band_state * volume * min(1, i / RATE / attack) * (1 - t) ** fade)
    return start, out


def rumble(start, length, cutoff, *, volume=1.0, fade=2.0, seed=2):
    """Deep filtered noise, driven a little so small speakers still carry it."""
    rng = Random(seed)
    first = second = 0.0
    out, count, k = [], int(length * RATE), cutoff * tau / RATE
    for i in range(count):
        t = i / count
        first += (rng.uniform(-1, 1) - first) * k
        second += (first - second) * k
        out.append(tanh(second * 14) * volume * min(1, i / 60) * (1 - t) ** fade)
    return start, out


def horn(start, pitch, length, volume=1.0, bright=1.0):
    """Soft brass. The overtones open as the note swells, then close again."""
    count, release = int((length + 0.18) * RATE), 0.18
    harmonics = [n for n in range(1, 13) if n * pitch < RATE * 0.4]
    out = [0.0] * count
    swell = []
    for i in range(count):
        t = i / RATE
        swell.append(min(1, t / 0.06) * min(1, max(0, (length + release - t) / release)))
    for n in harmonics:
        phase, step = 0.0, tau * pitch * n / RATE
        slope = 1.0 + 1.1 / bright
        for i in range(count):
            level = swell[i]
            out[i] += sin(phase + 0.05 * sin(tau * 5.2 * i / RATE)) * volume * level ** (1 + n * 0.25) / n ** slope
            phase += step
    return start, out


# --- Recipes ---

def shoot(tune=1.0):
    return [thump(0, 330 * tune, 900 * tune, 0.13, 0.55, 26),
            air(0, 0.14, 2600 * tune, 700, volume=0.5, band=0.5, fade=2.2),
            modes(0, 0.12, ((1175 * tune, 0.25, 34),))]


def hit(tune=1.0):
    return [thump(0, 120 * tune, 300 * tune, 0.1, 0.9, 38),
            air(0, 0.07, 1500 * tune, 500, volume=0.75, band=0.9, attack=0.001, fade=2.6)]


def defeat(tune=1.0):
    # A soft body fall that bursts into dust.
    return [thump(0, 95 * tune, 330 * tune, 0.22, 0.8, 17),
            air(0.015, 0.3, 1700 * tune, 330, volume=0.8, band=0.9, fade=2.1, seed=5),
            air(0.05, 0.22, 4200, 1900, volume=0.22, band=0.7, fade=2.0, seed=6)]


def pickup(tune=1.0):
    return [bell(0, 1480 * tune, 0.35, 0.6), bell(0.06, 1976 * tune, 0.5, 0.75)]


def build():
    # Three mallet blows on timber, then a tap on metal.
    blows = []
    for i, at in enumerate((0, 0.13, 0.26)):
        tone = (1.0, 1.08, 0.94)[i]
        blows += [modes(at, 0.16, ((310 * tone, 0.8, 34), (745 * tone, 0.5, 46), (1330 * tone, 0.3, 60))),
                  thump(at, 85, 190, 0.12, 0.6, 26),
                  air(at, 0.03, 3000, 1400, volume=0.4, attack=0.0005, seed=i + 1)]
    return blows + [modes(0.42, 0.55, ((1175, 0.35, 8), (2793, 0.2, 12), (4410, 0.12, 18)))]


def upgrade():
    # A harp run up a D major chord under a shimmer.
    run = [bell(i * 0.065, pitch, 0.8, 0.5) for i, pitch in enumerate((587, 740, 880, 1175, 1480))]
    return run + [bell(0.36, 1760, 1.0, 0.4),
                  air(0.1, 0.8, 3500, 5000, volume=0.13, band=0.25, attack=0.25, fade=1.5)]


def shield_break():
    rng = Random(11)
    shards = [modes(rng.uniform(0, 0.17) if i else 0, 0.35,
                    ((rng.uniform(1900, 7200), 0.32, rng.uniform(13, 32)),
                     (rng.uniform(3000, 9500), 0.18, rng.uniform(20, 45)))) for i in range(18)]
    return shards + [air(0, 0.2, 5200, 3400, volume=0.6, band=0.7, attack=0.0005, fade=2.6),
                     thump(0, 150, 420, 0.12, 0.6, 28)]


def charge():
    # Three war-horn calls over a drum, short enough for the warning at double speed.
    calls = []
    for at, pitch, length in ((0, 294, 0.2), (0.34, 294, 0.2), (0.68, 440, 0.42)):
        calls += [horn(at, pitch, length, 0.6, 1.5), horn(at, pitch / 2, length, 0.5, 1.2),
                  thump(at, 62, 150, 0.3, 0.7, 10)]
    return calls


def boss_enter():
    # A drum roll swells into two low brass chords and a gong.
    roll = [thump(i * 0.055, 58, 120, 0.3, 0.14 + 0.05 * i, 11) for i in range(11)]
    chords = []
    for at, root, length in ((0.62, 123.5, 0.36), (1.04, 92.5, 0.85)):
        chords += [horn(at, root * ratio, length, level, 1.5)
                   for ratio, level in ((1, 0.6), (1.5, 0.35), (0.5, 0.6), (2.0, 0.2))]
        chords += [thump(at, 48, 130, 0.7, 1.0, 5), rumble(at, 0.6, 180, volume=0.35)]
    gong = modes(1.04, 1.5, ((131, 0.25, 1.8), (207, 0.2, 2.2), (318, 0.15, 2.8), (467, 0.1, 3.5), (689, 0.07, 5)))
    return roll + chords + [gong]


def boss_death():
    # Timed to the animation: small blasts, a fall from 0.9 s and the burst at 1.7 s.
    scene = [horn(0, 185, 0.6, 0.22, 1.2), horn(0, 196, 0.6, 0.18, 1.2)]
    for i in range(11):
        at = 0.12 + 1.45 * (i / 11) ** 0.75
        scene += [air(at, 0.2, 1500 + i % 3 * 500, 260, volume=0.4, band=0.9, fade=2.2, seed=i),
                  thump(at, 70 + i % 4 * 9, 210, 0.2, 0.42, 16)]
    scene += [air(0.95, 0.55, 900, 260, volume=0.3, band=0.6, attack=0.3, fade=0.8, seed=20),
              thump(1.42, 52, 140, 0.35, 0.8, 10)]
    debris = [air(1.95 + i * 0.09, 0.16, 2600 - i * 170, 700, volume=0.17 * (1 - i / 11), seed=30 + i)
              for i in range(9)]
    return scene + debris + [
        thump(1.7, 34, 165, 1.2, 1.5, 3.6), rumble(1.7, 1.5, 420, volume=1.0, fade=2.0),
        air(1.7, 0.9, 3000, 220, volume=0.9, band=0.9, attack=0.001, fade=2.3, seed=40)]


def win():
    fanfare = []
    for at, length, chord in ((0, 0.12, (587,)), (0.16, 0.12, (587,)), (0.32, 0.12, (587,)),
                              (0.48, 0.36, (784, 988)), (0.9, 0.36, (880, 1109)), (1.32, 1.0, (1175, 1480, 880))):
        fanfare += [horn(at, pitch / 2, length, 0.42, 1.5) for pitch in chord]
        fanfare.append(horn(at, chord[0] / 4, length, 0.35, 1.0))
    fanfare += [thump(at, 73, 170, 0.5, 0.7, 7) for at in (0.48, 0.9, 1.32)]
    return fanfare + [bell(1.32 + i * 0.07, pitch, 1.1, 0.22) for i, pitch in enumerate((1175, 1480, 1760, 2349))]


def loss():
    lament = []
    for at, length, pitch, under in ((0, 0.42, 370, 123.5), (0.46, 0.42, 330, 110), (0.92, 0.42, 294, 98),
                                     (1.38, 1.0, 247, 61.7)):
        lament += [horn(at, pitch, length, 0.42, 0.8), horn(at, under, length, 0.5, 0.8)]
    return lament + [thump(1.38, 46, 110, 1.1, 0.8, 4)]


def clack(start, tone, volume):
    """One hard plastic contact: a burst of grit and a very short, dry ring."""
    return [air(start, 0.012, 5200 * tone, 3000 * tone, volume=1.1 * volume, band=0.8, attack=0.0003,
                seed=round(tone * 100)),
            modes(start, 0.05, ((1850 * tone, 0.55, 150), (3350 * tone, 0.45, 190), (5100 * tone, 0.25, 240)),
                  volume, 0.0003),
            thump(start, 210 * tone, 420 * tone, 0.035, 0.45 * volume, 90)]


def menu_move():
    # A light key: the same two contacts, closer together.
    return clack(0, 1.25, 0.8) + clack(0.032, 1.6, 0.4)


def menu_click():
    # "Ka-la": the key bottoms out, rattles, then springs back.
    return clack(0, 0.85, 1.0) + clack(0.045, 1.3, 0.35) + clack(0.075, 1.12, 0.65)


RECIPES = {
    'shoot': shoot, 'hit': hit, 'defeat': defeat, 'pickup': pickup,
    'build': build, 'upgrade': upgrade, 'shield_break': shield_break, 'charge': charge,
    'boss_enter': boss_enter, 'boss_death': boss_death, 'win': win, 'loss': loss,
    'menu_move': menu_move, 'menu_click': menu_click,
}
# Frequent sounds get three slightly different takes so they never drone.
VARIED = {'shoot': (0.94, 1.0, 1.06), 'hit': (0.88, 1.0, 1.13), 'defeat': (0.9, 1.0, 1.12),
          'pickup': (0.891, 1.0, 1.122)}


def render(parts):
    count = max(int(start * RATE) + len(samples) for start, samples in parts)
    mix = [0.0] * count
    for start, samples in parts:
        offset = int(start * RATE)
        for i, value in enumerate(samples):
            mix[offset + i] += value
    result, slow = [], 0.0
    for value in mix:
        slow += (value - slow) * 0.003  # Remove any constant offset, which would click.
        result.append(value - slow)
    tail = min(len(result), RATE // 60)
    for i in range(tail):
        result[-1 - i] *= i / tail
    loudest = max(map(abs, result))
    return array('h', (round(value / loudest * PEAK * 32767) for value in result))


def main(names):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name in names or RECIPES:
        tunes = VARIED.get(name)
        takes = ([(f'{name}_{i + 1}', RECIPES[name](tune)) for i, tune in enumerate(tunes)] if tunes
                 else [(name, RECIPES[name]())])
        for title, parts in takes:
            samples = render(parts)
            if sys.byteorder == 'big':
                samples.byteswap()
            with wave.open(str(OUTPUT / f'{title}.wav'), 'wb') as file:
                file.setnchannels(1)
                file.setsampwidth(2)
                file.setframerate(RATE)
                file.writeframes(samples.tobytes())
            print(f'{title}: {len(samples) / RATE:.2f} s')


if __name__ == '__main__':
    main(sys.argv[1:])
