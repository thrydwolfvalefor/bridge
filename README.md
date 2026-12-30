# Bridge

Bridge is a Windower 4 addon for FFXI that lets apps outside the game see what your characters are doing and send them commands. Those apps can be a Discord bot, a web page, or Claude on your PC.

It works through plain files, so anything that can read and write a file can use it. It runs on its own, so it keeps working even when another addon such as AutoAttack has crashed. It can reload that addon.

Current version: **1.1.0**

## Install

1. Put `Bridge.lua` in `Windower/addons/Bridge/`.
2. Add `lua l Bridge` to `Windower/scripts/init.txt`, so Bridge loads at startup.
3. Run `//lua l bridge` once to load it now.

## Files

Bridge creates these files under `addons/Bridge/data/`:

| File | What it is |
|---|---|
| `inbox/<Character>.txt` (or `inbox/all.txt`) | Commands to run, one per line. Bridge checks this file every 2 s, runs each command once, and empties the file. |
| `out/<Character>.txt` | A record of what ran and what was refused. For 20 s after each command it also holds the addons' chat lines (AutoAttack, GardenHelper, MuleLogger, GearSwap). |
| `status/<Character>.json` | Character status, rewritten every 5 s (fields below). |
| `allow.txt` (optional) | Your own allow list, one Lua pattern per line. It replaces the default list. |

### The allow list

By default only these commands run:

- `aa …`, `gh …`, `ml …`, `gs …`
- `lua r|l|u|reload|load|unload <addon>`
- `wait <seconds>`
- `bridge update`, `bridge update check`, `bridge status`

Anything else is refused and recorded in the out file.

### The status file

The status file holds:

- name and job;
- HP, MP and TP, with HP% and MP%;
- status: idle, engaged, dead, resting, event or mount;
- zone, zone id and position;
- target: name, HP%, distance, and whether it is claimed;
- gil, and inventory used / max;
- Prism Powder and Silent Oil counts;
- buffs;
- party: name, HP%, MP% and TP;
- `aa_farm`: AutoAttack's farm status. AutoAttack v9.14 and later write it to `autoattack/data/remote/<Character>_farm.txt`.

## Commands

| Command | What it does |
|---|---|
| `//bridge` | Shows where the files are. |
| `//bridge status` | Writes the status file now. |
| `//bridge update` | Gets the newest version from this repo and checks each file: its size, that `.lua` files load, and the version. Only then are the files replaced. The old files go to `backups/v<old>/`, and Bridge reloads itself. |
| `//bridge update check` | Only says whether a newer version is available. |

## Releasing

1. Change `_addon.version` in `Bridge.lua`.
2. Run `python3 tools/make_manifest.py`.
3. Commit and push to `main`.
