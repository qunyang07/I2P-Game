# Auditorium Defense

A bilingual defense game set at the NTHU Auditorium. Protect the auditorium, collect parts and energy, and build defenses between waves. The main menu offers **Standard** and **Endless** modes, plus a guided tutorial, controls, and an encyclopedia.

## Run

Install Pygame from the project folder.

```sh
python -m pip install pygame
```

- Traditional Chinese 繁體中文版 · `python game_zh.py`
- English version · `python game_en.py`

Both commands launch the same game. English, Latin text, and numbers use the bundled bold GNU Unifont pixel font, while Traditional Chinese uses its T-source build.

## Game modes

- **Standard · Normal** has five waves and a final Boss encounter. The battlefield background changes at wave 4.
- **Standard · Hard** has eight waves, with Tung Tung Tung Sahur on wave 5 and Tralalero Tralala on wave 8. It adds two purchasable build sites and makes enemies more dangerous.
- **Endless** starts with a preparation phase, 18 parts, and 8 energy. The camera follows the defender across a 1312 × 912 map. The minimap shows the defender and the auditorium, with red dots for live Bosses. There are 32 build sites, including 12 unlocked inner sites, 16 purchasable middle-ring sites, and 4 purchasable sites beyond the middle ring, one toward each map corner. The pixel-art scenery thins out from the center into open grass in both palettes.

Endless waves grow larger and tougher. A Boss appears every fifth wave. Starting on wave 15, Bosses can appear alongside regular enemies. Tralalero Tralala joins Tung Tung Tung Sahur on Boss waves from wave 20. These waves feature two Bosses, rising to three from wave 40. Each Boss advances through its own three stages. The run ends when either the defender or the auditorium runs out of health, and the results screen shows how many waves you cleared.

From Endless wave 11, one random regular enemy becomes a giant. The number increases by one every five waves, capped at 10% of regular spawns. Giants have orange health bars, 2.5× normal HP and 70% movement speed. Defeating one releases two regular enemies of the same type. Both must be defeated to clear the wave.

After a daytime Endless wave, there is a 12% chance that the next wave will be a night event. A warning appears during preparation. During the event, the map switches to its night palette and enemies move 18% faster, have 25% more health, and drop more resources. A defeated Endless Boss drops 12 parts and 6 energy by day, or 16 parts and 8 energy at night.

## Endless leaderboard

Open the leaderboard from the main menu or an Endless results screen. Choose **Record score** after a run to enter a nickname and save the result. The top 10 are ranked by waves cleared, then remaining auditorium HP. Exact ties keep the earlier entry first.

Scores are stored locally in your home directory under `.i2p_game/leaderboard.sqlite3`. Runs that use developer tools to change waves, resources, enemies, or invincibility count as practice runs.

## Controls

| Action | Input |
| --- | --- |
| Move | WASD |
| Melee attack | Press Space or right-click the battlefield in either mode. Left-click also works in Standard. |
| Ranged attack | Automatic in Standard. Aim with the cursor and click or hold the left mouse button in Endless. |
| Zoom between follow view and full map | Mouse wheel in Endless. Scroll up to zoom in and down to zoom out. |
| Select a build site during preparation | Click a site, press Left or Right, or press P to cycle |
| Select or build a defense | Up or Down to select a defense, Enter to build with the site selected, or press 1–5 to build directly. You can also use the defense buttons. |
| Repair the auditorium or upgrade a defense | R to repair, U to upgrade |
| Dismantle the selected defense | Delete, then confirm |
| Start the next wave | Backspace |
| Change game speed | Q to cycle 1×, 1.5×, and 2× |
| Navigate menus | Tab or Shift+Tab to move focus, Enter to activate, and Esc to go back or pause |
| Open the guide from the main menu | H |

## Developer mode

During combat, preparation, or an upgrade choice, press **F3** to slide the developer panel in from the right. The game pauses while the panel is open. Choose a resource step of **1**, **10**, **100**, or **1000**, then use the **−** and **+** buttons next to parts or energy. The keyboard **−** and **+** shortcuts adjust both resources by that step. Changing waves clears the battlefield and starts the selected wave. In combat or preparation, choose an enemy with the arrow keys and select **Place**. The panel slides out to the right and a translucent enemy sprite previews the placement position at battlefield scale. Click the battlefield to place enemies repeatedly. Select **Cancel placement** or press **Esc** to return to the panel. Only one Boss can be placed at a time. Outside placement mode, click outside the panel or press **F3** to close it.

## Combat and upgrades

- **Naimouse (奶鼠)** appears from wave 2 in Normal, Hard, and Endless. It attacks in melee and lays a red milk egg every 3 seconds of walking. Each egg has 40% of a regular Naimouse's HP. Break it before the gold bar fills in 4 seconds or a new Naimouse will hatch. Eggs survive their parent and count toward clearing the wave. Hatched clones grant XP and count as kills but drop no parts or energy, even at night.
- Each enemy can be stunned by traffic lights or knocked back by Steak **three times in total** across all towers. The limit carries over between phases of the same Boss. Steak still deals damage after the limit is reached.
- The defender's starting ranged interval is **0.49 seconds**. Melee attacks hit enemies within a circle around the defender, and the defender and Boss have directional walk animations.
- A Boss returns from another entry point after its first two health bars are depleted. Tung Tung Tung Sahur uses orbiting eggs in stage two and swings its club to send fissures across the ground in stage three. Tralalero Tralala marks a lane before charging in stage two. In stage three, it marks up to three spots near the defender where geysers erupt in sequence.
- Parts and energy fly toward the defender when nearby. Uncollected drops flash after 16 seconds on the ground and disappear after 20 seconds. Dismantling a defense refunds half of its build and upgrade costs, rounded down for each resource.
- In every mode, repairing the auditorium restores up to 38 HP. Each repair costs 4 parts on Wave 1 and 1 more part per wave. The price stays the same throughout a wave, including Boss preparation.
- Each level-up offers three random choices. Standard upgrades cover damage, health, movement speed, melee reach, ranged fire rate, and loot pickup range. Endless also offers multishot, larger bolts, shorter melee cooldown, and orbiting eggs that damage enemies and intercept hostile projectiles.
- Standard defenses reach Lv.3. Endless defenses have no level cap. At Lv.4, the egg launcher gains multishot, construction walls draw in nearby enemies, Steak collects nearby drops, and Cheng Kung Lake summons short-lived NaiFrogs that seek enemies and deal splash damage. The built-in upgrade panel shows each effect and its cost.

## Project layout

- `i2p_game/launcher.py` and `canvas.py` handle startup, input events, and the Pygame and Tkinter drawing backends.
- `i2p_game/game.py`, `config.py`, and `models.py` contain the simulation, balance data, and game objects.
- `i2p_game/interface.py` handles menus, the tutorial, the HUD, and battlefield drawing.
- `i2p_game/endless.py`, `endless_upgrades.py`, `endless_terrain.py`, and `endless_view.py` handle Endless waves, upgrades, terrain, the camera, and the minimap.
- The `boss_*.py`, `defender_walk.py`, and `combat_fx.py` modules contain the special attacks, sprite animation, and combat effects.
- `i2p_game/artwork.py` maps runtime images from `assets/images(new)/` to their in-game sizes.
