#!/usr/bin/env python3
"""Bridge release: writes manifest.txt, then releases/Bridge v<version>.zip (a Bridge/ folder
with the addon, README and Discord bot, ready to unzip into Windower/addons/). Run from the repo root
or from Windower/addons/Bridge."""
import os, re, subprocess, sys, zipfile
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
os.chdir(root)
subprocess.run([sys.executable, os.path.join(here, 'make_manifest.py')], check=True)
v = re.search(r"_addon\.version = '([^']+)'", open('Bridge.lua', encoding='utf-8').read()).group(1)
os.makedirs('releases', exist_ok=True)
z = os.path.join('releases', 'Bridge v%s.zip' % v)
with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
    for f in ('Bridge.lua', 'README.md', 'bridge_bot.py', 'start_bot.bat', 'item_notes.txt', 'gear_review.py', 'farm_next.json', 'vorseals.py'):
        zf.write(f, 'Bridge/' + f)
print('Release v%s -> %s' % (v, os.path.abspath(z)))
