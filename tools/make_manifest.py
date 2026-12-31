#!/usr/bin/env python3
"""Writes manifest.txt (version + byte sizes) for //bridge update. Run from the repo root."""
import os, re
FILES = ['Bridge.lua', 'README.md', 'bridge_bot.py', 'start_bot.bat', 'item_notes.txt', 'gear_review.py', 'farm_next.json', 'vorseals.py']
v = re.search(r"_addon\.version = '([^']+)'", open('Bridge.lua', encoding='utf-8').read()).group(1)
lines = ['version=' + v] + ['file=%s %d' % (f, os.path.getsize(f)) for f in FILES]
open('manifest.txt', 'w', newline='\n').write('\n'.join(lines) + '\n')
print('\n'.join(lines))
