"""Sound effects and music. Game rules only name a cue; this decides how it is heard."""

from random import Random

from .artwork import ASSET_DIR

SFX_DIR = ASSET_DIR / 'audio' / 'sfx'
MUSIC_FILE = ASSET_DIR / 'audio' / 'bgm.wav'
MUSIC_VOLUME = 0.32
PAUSED_MUSIC = 0.4  # Share of the volume kept behind the pause menu.
MUSIC_FADE = 0.8  # Seconds for a full change in volume.
CHANNELS = 20
RESERVED = 4  # Kept free for the cues a crowded fight must never drown out.
MENU_CHANNEL = RESERVED
# Volume and the shortest gap between repeats, in seconds.
CUES = {
    'shoot': (0.22, 0.07),
    'hit': (0.20, 0.10),
    'defeat': (0.30, 0.08),
    'pickup': (0.28, 0.06),
    'build': (0.50, 0.10),
    'upgrade': (0.42, 0.10),
    'level_up': (0.42, 0.0),
    'shield_break': (0.45, 0.10),
    'charge': (0.38, 1.0),
    'boss_enter': (0.48, 1.0),
    'boss_death': (0.55, 1.0),
    'bark': (0.36, 0.7),
    'menu_move': (0.40, 0.04),
    'menu_click': (0.70, 0.05),
    'win': (0.55, 1.0),
    'loss': (0.45, 1.0),
}
PRIORITY = {'charge', 'boss_enter', 'boss_death', 'level_up', 'win', 'loss'}


class SoundBank:
    def __init__(self, mixer):
        self.mixer = mixer
        mixer.set_num_channels(CHANNELS)
        mixer.set_reserved(RESERVED + 1)
        self.rng = Random()
        self.waits = {}
        self.paused = False
        self.takes = {}
        for cue, (volume, _) in CUES.items():
            self.takes[cue] = [mixer.Sound(str(path)) for path in sorted(SFX_DIR.glob(f'{cue}*.wav'))]
            for sound in self.takes[cue]:
                sound.set_volume(volume)
        self.music_level = None  # Until a track is playing.

    def start_music(self):
        """Loop the track for as long as the game is open."""
        self.mixer.music.load(str(MUSIC_FILE))
        self.mixer.music.set_volume(0)
        self.mixer.music.play(-1)
        self.music_level = 0.0

    def update_music(self, dt, *, paused, muted, focused):
        if self.music_level is None:
            return
        goal = 0 if muted or not focused else MUSIC_VOLUME * (PAUSED_MUSIC if paused else 1)
        if goal != self.music_level:
            step = MUSIC_VOLUME * dt / MUSIC_FADE
            self.music_level += max(-step, min(step, goal - self.music_level))
            self.mixer.music.set_volume(self.music_level)

    def update(self, dt, cues, *, paused=False, muted=False, focused=True, music_muted=None):
        """Keep gameplay effects paused while allowing menu clicks."""
        self.update_music(dt, paused=paused, muted=muted if music_muted is None else music_muted,
                          focused=focused)
        if paused != self.paused:
            self.paused = paused
            (self.mixer.pause if paused else self.mixer.unpause)()
            if paused:
                self.mixer.Channel(MENU_CHANNEL).unpause()
        self.waits = {cue: left - dt for cue, left in self.waits.items() if left > dt}
        if muted:
            return
        for cue in CUES:
            if paused and cue != 'menu_click':
                continue
            if cue in cues and cue not in self.waits and self.takes[cue]:
                self.play(cue)

    def play(self, cue):
        if cue == 'menu_click':
            channel = self.mixer.Channel(MENU_CHANNEL)
        elif cue in PRIORITY:
            channels = [self.mixer.Channel(index) for index in range(RESERVED)]
            channel = next((item for item in channels if not item.get_busy()), channels[0])
        else:
            channel = self.mixer.find_channel()
        if channel is not None:
            channel.play(self.rng.choice(self.takes[cue]))
            self.waits[cue] = CUES[cue][1]

    def stop(self):
        self.mixer.stop()
        self.waits.clear()


def load_sounds(pygame):
    """Return a sound bank, or None when no audio device or files are available."""
    if not pygame.mixer.get_init():
        return None
    try:
        bank = SoundBank(pygame.mixer)
    except (pygame.error, OSError) as error:
        print(f'Sound effects unavailable: {error}')
        return None
    try:
        bank.start_music()
    except (pygame.error, OSError) as error:
        print(f'Music unavailable: {error}')
    return bank
