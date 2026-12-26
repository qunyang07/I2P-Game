# Auditorium Defense

A bilingual defense game set at the NTHU Auditorium. Protect the auditorium, collect parts and energy, and build defenses between waves. The main menu offers **Standard**, **Endless**, and **Training ground**, plus a guided tutorial, controls, and an encyclopedia.

## Run

Use Python 3.10 or newer. From the project folder, install Pygame.

```sh
python -m pip install pygame
```

- Traditional Chinese 繁體中文版 · `python game_zh.py`
- English version · `python game_en.py`

Both commands launch the same game. English, Latin text, and numbers use the bundled bold GNU Unifont pixel font, while Traditional Chinese uses its T-source build.

## First round

Open the guided tutorial to practice movement, melee, collecting drops, building, upgrading, and repairing. Press **H** on the main menu for the controls sheet.

- You start in front of the auditorium. Walk around its circular boundary or move diagonally to slide along it. A direct approach stops at the edge.
- Watch for gold gears and purple crystals. Move close to collect them. The matching resource counter lights up when each pickup arrives.
- During preparation, select a site and choose a defense. Hover over a defense or focus it with the keyboard to see its picture and effects. A white circle marks the selected tower's range. A light blue circle marks Steak's collection range once unlocked.
- Keep both health bars above zero. If either reaches zero, the camera zooms in on the fallen defender or exploding auditorium. The defeat animation plays at half speed even during a 2× run. The results buttons activate when the panel settles.

## Game modes

- **Training ground** offers three drills on the Endless field. **Shooting** fixes the defender in place for 5, 6 or 8 timed waves. Each wave has near and far targets. Easy targets stand still. In higher difficulties, Bears patrol at a fixed speed and Small bears randomly change direction, stop, or sprint. Small bears make up more than half of the targets in each wave. Targets spawn and move throughout the starting camera view. Click for an immediate shot or hold to fire at the usual rate. **Movement** asks you to survive for 20, 30 or 40 seconds while enemies charge and incoming bullets cross the field. Use WASD to dodge. The bar above each chaser drains as it approaches despawn and turns red in the final second. Up to two chasers can be active at once, with faster replacements and barrages on Hard. Barrages alternate between aimed volleys, horizontal and vertical walls, and radial spreads. Fog rolls in during the final stage. Orange-red arrows preview the direction of approaching shots. Spread volleys have a longer warning on higher difficulties. Hard bullet walls leave their opening inside the current camera view. Bullets start at least 350 world units away and usually pass to one side of where you were when the warning appeared. Both drills use an open field and end on a dedicated completion or failure screen. Press **R** to retry or **Esc** to return to the training menu.
- **Free training** starts with 100 parts, 100 energy and invincibility enabled. Use **F3** to open or close the controls. Build during preparation, or set a wave and close the panel to start the fight. For **Free practice**, select an enemy, press **Place**, click the field, then close the panel to resume. Defeating the last placed enemy returns you to preparation with your defenses intact. **Back to prep** lets you end the drill early. Free training does not qualify for a leaderboard. Shooting and movement drills use a 0–999,999 point scale. Shooting weights accuracy at 70% and speed at 30%, then scales by the share of targets cleared. Movement scores by the fraction of the drill survived. Each damaging hit reduces the earned points by 4% of the survival score, up to a 20% total reduction. The movement leaderboard recalculates earlier scores using the saved time and hit count. Hard movement mixes seven-shot fans, five-shot bursts and dense walls with safe gaps.
- **Standard · Normal** has five waves and a final Boss encounter. Both Standard difficulties switch to a night backdrop with occasional lightning from wave 4. The night bonuses below apply only to Endless events.
- **Standard · Hard** has eight waves, with Tung Tung Tung Sahur on wave 5 and Tralalero Tralala on wave 8. It adds two purchasable build sites and makes enemies more dangerous.
- **Endless** starts with a preparation phase, 18 parts, and 8 energy. The camera follows the defender across a 1312 × 912 map. The minimap shows the defender, the auditorium, enemies, and resource drops. Red dots mark enemies, with larger red dots for live Bosses. There are 32 build sites, including 12 unlocked inner sites, 16 purchasable middle-ring sites, and 4 purchasable sites beyond the middle ring, one toward each map corner. The pixel-art scenery thins out from the center into open grass in both palettes.

Endless waves grow larger and tougher. A Boss appears every fifth wave. Starting on wave 15, Bosses can appear alongside regular enemies. Tralalero Tralala joins Tung Tung Tung Sahur on Boss waves from wave 20. These waves feature two Bosses, rising to three from wave 40. Each Boss advances through its own three stages. The run ends when either the defender or the auditorium runs out of health, and the results screen shows how many waves you cleared.

From Endless wave 11, one random regular enemy becomes a giant. The number increases by one every five waves, capped at 10% of regular spawns. Giants have orange health bars, 2.5× normal HP and 70% movement speed. Defeating one releases two regular enemies of the same type. Both must be defeated to clear the wave.

From wave 15, the last 20% of each wave's regular enemies charge in together from one side. A warning sign blinks at that side for 3 seconds before they enter and stays until the last one is in. If the entrance is off screen, the sign sits at the nearest screen edge.

Elites also appear from wave 15. They make up 12% of regular enemies at first, rising by 0.5 points per wave to 25%. They have 1.5× HP and drop double loot. The badge beside an elite's health bar and the color of its outline show its trait.

| Elite | Trait |
| --- | --- |
| Swift (疾速, yellow) | Sprints at double speed for 0.8 seconds every 2.8 seconds. |
| Shield (護盾, blue) | Blocks its first five hits completely. Hits that land within 0.15 seconds use one charge. |
| Frenzy (狂暴, pink) | At half HP or below, moves 50% faster and deals 40% more damage. |

After wave 10, regular enemies gain 5% HP every wave and Bosses gain 5.5%. All enemy damage rises by 1.5% per wave. These gains compound. Regular enemy speed rises by 8% of its wave 10 value once every ten waves, up to +40% from wave 51. Boss speed does not follow these steps.

## Boss relics

Hard grants a relic after the first boss on wave 5. Endless grants one choice per defeated boss, even when multiple bosses fall together. Normal has no relics. Finish all three health bars to earn a choice. The fight freezes for a 2.8-second death scene, and the relic menu opens when it ends. Combat pauses while you choose, and any pending level-ups follow the relics.

Each draft offers one power from the defeated boss and two shared powers while available. Acquired relics last for this run and never repeat, including spent one-use powers. Shared powers replace exhausted boss options. If fewer than three eligible choices remain, free stat boosts fill the empty slots without consuming XP. Hover over the icons in the combat panel to see effects and cooldowns.

| Source | Powers |
| --- | --- |
| Ranged | Chain Lightning, Piercing Shots, Mirror Image |
| Melee | Aftershock, Vampiric Fist, Battle Instinct |
| Survival | Aegis, Second Life, Guardian’s Oath |
| Defense | Command Aura, Focus Fire, Field Engineer |
| Tung Tung Tung Sahur | Earthsplitter, Egg Barrage |
| Tralalero Tralala | Abyssal Dash, Undertow |

## Endless wave events

Wave 1 is always clear. Preparation shows the next event, and the start button keeps its name after the forecast fades. Events last one wave, never stack, and cannot repeat immediately. Night has a 12% chance after a daytime wave. Another 33% of rolls select one of the other eligible events with equal probability.

| Event | Effect |
| --- | --- |
| Night (夜晚事件) | Night map and lightning. Enemies move 18% faster, gain 25% HP and drop more loot. Bosses drop 16 parts and 32 energy instead of 12 and 24. |
| Downpour (暴雨) | The defender moves 15% slower and enemies move 20% slower. |
| Dense fog (濃霧) | Regular enemies are visible on the field and minimap only within 220 units of the defender or 145 of the auditorium. Bosses stay visible and towers still target normally. |
| Bear rush (熊群暴走) | 5–12 extra small bears rush in from the announced direction before normal spawns. |
| Mutation (基因突變) | From wave 11, double the regular giant count. All enemies gain 20% HP and deal 15% more damage. |
| Campus festival (校慶) | Gain 8 parts and 4 energy at wave start. The auditorium takes 30% less damage this wave. |

## Local leaderboards

Open the leaderboard from the main menu or an Endless results screen. Choose **Record score** after a run to enter a nickname and save the result. The top 10 are ranked by score, then waves cleared, then remaining auditorium HP. Exact ties keep the earlier entry first. Older entries with no score rank below scored entries and keep their relative order.

Endless scores are whole numbers from 0 to 999,999. Waves cleared account for up to 760,000 points. The other points come from combat speed (55,000), enemy and Boss kills (55,000), damage dealt by the player and towers (60,000), and damage efficiency (70,000). The speed bonus compares active combat time with a target based on waves and kills. For the same progress and kills, finishing faster earns more points. Damage efficiency uses the HP lost by the defender, the auditorium and defenses throughout the run, with a smaller penalty for defenses absorbing hits. The score appears before you register it.

Shooting and movement training each have separate Easy, Normal, and Hard top-10 lists. Completing a drill opens nickname entry automatically. You can cancel and choose **Record score** from the result screen later. Each attempt can be saved once. Each difficulty ranks by score, then registration order. Shooting entries show accuracy and time. Movement entries show survival time.

Scores are stored locally in your home directory under `.i2p_game/leaderboard.sqlite3`. Runs that use developer tools to change waves, resources, enemies, or invincibility count as practice runs.

## Controls

| Action | Input |
| --- | --- |
| Move | WASD. Combine two directions to move diagonally. |
| Choose a relic | Click a card, press 1–3, or select with arrows and press Enter. |
| Abyssal Dash | After taking this relic, press Shift while moving. Cooldown is 5 seconds. |
| Pick up parts or energy | Walk near a drop. No click is needed. |
| Melee attack | Press Space or right-click the battlefield in either mode. Left-click also works in Standard. |
| Ranged attack | Automatic in Standard. Aim with the cursor and click or hold the left mouse button in Endless. |
| Zoom between follow view and full map | Mouse wheel in Endless. Scroll up to zoom in and down to zoom out. |
| Select a build site during preparation | Click a site, press Left or Right, or press P to cycle |
| Unlock a site | Click a locked site during preparation to pay the displayed cost in parts and energy. |
| Choose a level-up | Press 1–3 or click a card. Press R or click Reroll to replace all three choices once per level. |
| Select or build a defense | Up or Down to select a defense, Enter to build with the site selected, or press 1–6 to build directly. Use the wheel or drag the list or scrollbar to scroll. Click and release a defense to build. Scrolling over the Endless battlefield still zooms the map. |
| Repair the auditorium or upgrade a defense | R to repair, U to upgrade |
| Dismantle the selected defense | Delete, then confirm |
| Start the next wave | Backspace |
| Change game speed | Q to cycle 1×, 1.5×, and 2× |
| Navigate menus | Tab or Shift+Tab to move focus, Enter to activate, and Esc to go back or pause |
| Switch between Traditional Chinese and English | Pause with Esc and select the globe icon |
| Toggle game audio | Use the note and speaker on the main menu or their matching icons in Pause. Both menus share the same settings. M toggles sound effects. |
| Restart | R while paused or on the results screen |
| Open the guide from the main menu | H |

## Visual and audio cues

- A successful melee input switches NaiFrog to a fighting stance and plays a laugh. Pressing the attack key during cooldown does not replay the sound. Sound effects cover menu buttons, shots, hits, defeats, pickups, building, upgrades, broken shields, the charge alarm, Steak barks, Boss entrances and deaths, victory, and defeat. A 60-second orchestral track loops throughout the game, plays more quietly while paused, and fades out when the window loses focus. Press **M** to turn all sound off or on. The game can run without an audio device.
- The traffic light sends out a yellow-green wave. Enemy hits kick up dust at the wall or auditorium, and a destroyed wall produces a larger cloud. A red flash around the battlefield warns of auditorium damage.
- A name banner and brief camera shake announce each new Boss. Watch for flying debris when Tung Tung Tung Sahur arrives and water spray when Tralalero Tralala arrives.

## Developer mode

During combat, preparation, or an upgrade choice, press **F3** to slide the developer panel in from the right. The game pauses while the panel is open. Choose a resource step of **1**, **10**, **100**, or **1000**, then use the **−** and **+** buttons next to parts or energy. The keyboard **−** and **+** shortcuts adjust both resources by that step. Changing waves clears the battlefield and starts the selected wave. In combat or preparation, choose an enemy with the arrow keys and select **Place**. The panel slides out to the right and a translucent enemy sprite previews the placement position at battlefield scale. Click the battlefield to place enemies repeatedly. Select **Cancel placement** or press **Esc** to return to the panel. Only one Boss can be placed at a time. Outside placement mode, click outside the panel or press **F3** to close it.

## Combat and upgrades

- **Naimouse (奶鼠)** appears from wave 2 in Normal, Hard, and Endless. It attacks in melee and lays a red milk egg every 3 seconds of walking. Each egg has 40% of a regular Naimouse's HP. Break it before the gold bar fills in 4 seconds or a new Naimouse will hatch. Eggs survive their parent and count toward clearing the wave. Hatched clones grant XP and count as kills but drop no parts or energy, even at night.
- Each enemy can be stunned by traffic lights or knocked back by Steak **three times in total** across all towers. The limit carries over between phases of the same Boss. Steak still deals damage after the limit is reached.
- The defender's starting ranged interval is **0.49 seconds**. Melee attacks hit enemies within a circle around the defender, and the defender and Boss have directional walk animations.
- A Boss returns from another entry point after its first two health bars are depleted. Tung Tung Tung Sahur uses orbiting eggs in stage two and swings its club to send fissures across the ground in stage three. Tralalero Tralala marks a lane before charging in stage two. In stage three, it marks up to three spots near the defender where geysers erupt in sequence.
- Defeated enemies drop 2 energy for every part. Regular enemies and Standard Bosses drop 1 part and 2 energy, doubled in Hard. Endless Bosses drop 12 parts and 24 energy. Hatched Naimouse clones drop nothing.
- Parts and energy fly toward the defender when nearby. Uncollected drops flash after 16 seconds on the ground and disappear after 20 seconds. Dismantling a defense refunds half of its build and upgrade costs, rounded down for each resource.
- In every mode, repairing the auditorium restores up to 38 HP. Each repair costs 4 parts on Wave 1 and 1 more part per wave. The price stays the same throughout a wave, including Boss preparation.
- Building and repairing cost only parts. Unlocking a locked pad still uses both resources. Defense upgrades cost 2 parts and 5 energy for Lv.2, then 3 parts and 8 energy for Lv.3. Each further level in Endless adds 1 part and 3 energy to the previous price.
- Rerolling costs 2 energy at player levels 1–2, 3 at levels 3–4, and 1 more every two levels thereafter. Choosing a card is free.
- Each level-up offers three random choices. Standard upgrades cover damage, health, movement speed, melee reach, ranged fire rate, and loot pickup range. Endless also offers multishot, larger bolts, shorter melee cooldown, and orbiting eggs that damage enemies and intercept hostile projectiles.
- **Vending machine (販賣機)** costs 20 parts and has 30 HP. It draws enemies within 110 units to attack it in all modes. It dispenses 1 part and 1 energy after 8 seconds of combat, once per wave at Lv.1. Each upgrade adds one batch per wave and one drop per batch, alternating parts and energy. Batches are 8 seconds apart. Boss preparation and phase changes share the same wave limit. Upgrading does not increase or restore HP. In Endless, its maximum HP grows 2% per wave after wave 10, and a damaged machine keeps the same share of its HP. From Endless Lv.4 each batch includes a snack that heals the defender for up to 8 HP. Snacks stay on the ground at full health until collected or expired.
- Standard defenses reach Lv.3. Endless defenses have no level cap. At Lv.4, the egg launcher gains multishot, construction walls draw in nearby enemies, Steak collects nearby drops, and Cheng Kung Lake summons short-lived NaiFrogs that seek enemies and deal splash damage. The built-in upgrade panel shows each effect and its cost.

## Project layout

- `i2p_game/launcher.py` and `canvas.py` handle startup, input events, and the Pygame and Tkinter drawing backends.
- `i2p_game/game.py`, `config.py`, and `models.py` contain the simulation, balance data, and game objects.
- `i2p_game/interface.py` handles menus, the tutorial, the HUD, and battlefield drawing.
- `i2p_game/endless.py`, `endless_upgrades.py`, `endless_terrain.py`, and `endless_view.py` handle Endless waves, upgrades, terrain, the camera, and the minimap.
- The `boss_*.py`, `defender_walk.py`, and `combat_fx.py` modules contain the special attacks, sprite animation, and combat effects.
- `i2p_game/late_waves.py` holds the closing charge and elite traits. `elite_fx.py` draws the elite auras and badges.
- `i2p_game/scene_fx.py` controls footsteps, lightning, Boss entrances, and defeat sequences. `signal_wave.py` draws traffic-light waves and `resource_icons.py` draws the pixel icons for parts and energy.
- `i2p_game/artwork.py` maps game images and the title background to `assets/images(new)/`. Both renderers use the same image set, including `Naifrog_fight.png`, `wall-pixel.png`, and `cheng-kung-lake-blue.png`.
- `assets/audio/naifrog_laughing.mp3` supplies the melee sound. `tools/make_sounds.py` synthesizes the effects in `assets/audio/sfx/` except `bark.wav`, a trimmed dog bark recording, and `i2p_game/audio.py` plays them with a volume and a minimum gap for each. `tools/make_music.py` composes and renders the looping track `assets/audio/bgm.wav`. The bundled fonts are in `assets/fonts/`.

## Tests

Run the regression suite from the project folder.

```sh
python -m unittest discover
```
