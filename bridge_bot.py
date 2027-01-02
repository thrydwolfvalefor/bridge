#!/usr/bin/env python3
"""Bridge Discord bot: status cards, buttons and alerts for the characters on THIS PC.

It talks to the game only through Bridge's files (addons/Bridge/data/): it reads
status/<Character>.json and out/<Character>.txt and writes inbox/<Character>.txt.
Start it with start_bot.bat. The first start asks for its settings, kept in
data/bot_config.json. That file holds the bot token: never post or share it.

Every PC runs its own copy and shows its own characters. Several PCs can use one channel,
with one bot (same token) or a bot each: a button is answered only by the PC that posted it.
"""
import asyncio
import getpass
import glob
import hashlib
import importlib
import importlib.util
import io
import json
import logging
import math
import os
import platform
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile
import zlib
from collections import Counter

import gear_review
import vorseals

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
CONFIG = os.path.join(DATA, 'bot_config.json')
PC = re.sub(r'[^A-Za-z0-9-]', '', platform.node())[:24] or 'pc'
STATE = os.path.join(DATA, 'bot_state_%s.json' % PC)

FRESH = 30          # s: a status file older than this = the character is offline
BAG_PAGE = 25   # items on a page of Inventory: as many as Discord's menu takes
CLOSING = 'closing the game'   # Bridge's last step of a shutdown
ALL = 'all'         # Bridge's inbox for whoever is logged in on this PC
OFFLINE_ALERT = 180  # s without a status before the offline alert
FARM_STALE = 180    # s without a farm line before "AA stopped reporting"
QUIET = 300         # s without alerts for a character after a command from Discord
EXIT_SETUP, EXIT_RESTART = 3, 75

# "farm": "di" starts the Domain Invasion farm, "home" warps home,
# "stockup" buys supplies, "fight" is aa fight, "disband" ends the party (all ask first when a farm is running).
# {farm} = the last farm AA reported (or the last "aa farm ..." sent from Discord).
# "show": farm / party / gear answer from the status files without sending anything to the game;
# screen and portrait take screenshots; update loads and updates the addons.
# "confirm": asks first. "edit": opens the command box with the text filled in.
# Your own list: "buttons" in bot_config.json (it replaces this one; 24 at most).
# "not_on": characters whose card doesn't have the button; "only_on": the only ones that do.
FRIENDS = ['Mythrandiir', 'Vayne', 'Scracheebrat']   # MuleLogger is not theirs
# "row": one row of the card for each category.
BUTTONS = [
    # fighting
    {'label': 'Farm Tomb', 'style': 'green', 'farm': 'tomb', 'row': 0},
    {'label': 'Farm DI', 'style': 'green', 'farm': 'di', 'row': 0},
    {'label': 'Restart farm', 'style': 'green', 'commands': ['bridge farm {farm}'], 'row': 0},
    {'label': 'AA fight', 'style': 'green', 'farm': 'fight', 'row': 0},
    {'label': 'AA stop', 'style': 'red', 'commands': ['aa stop'], 'row': 0},
    # the character (blue: this row and the start of the next)
    {'label': 'Inventory', 'style': 'blue', 'show': 'inventory', 'row': 1},
    {'label': 'Gear', 'style': 'blue', 'show': 'gear', 'row': 1},
    {'label': 'Stock Up', 'style': 'blue', 'farm': 'stockup', 'row': 1},
    {'label': 'Vorseals', 'style': 'blue', 'show': 'vorseals', 'row': 1},
    {'label': 'Send logs now', 'style': 'blue', 'show': 'logs', 'row': 1},
    {'label': 'Friends', 'style': 'blue', 'show': 'friends', 'row': 2},
    # home, garden and mules (green)
    {'label': 'Home', 'style': 'green', 'farm': 'home', 'row': 2},
    {'label': 'GH full', 'style': 'green', 'commands': ['gh full'], 'row': 2},
    {'label': 'ML smart', 'style': 'green', 'commands': ['ml smart'], 'not_on': FRIENDS, 'row': 2},
    {'label': 'ML login', 'style': 'green', 'commands': ['ml login'], 'not_on': FRIENDS, 'row': 2},
    # Bridge and the PC
    {'label': 'Command…', 'style': 'grey', 'edit': '', 'row': 3},
    {'label': 'Screenshot', 'style': 'grey', 'show': 'screen', 'row': 3},
    {'label': 'New portrait', 'style': 'grey', 'show': 'portrait', 'row': 3},
    {'label': 'Mute 1 hour', 'style': 'grey', 'show': 'mute', 'row': 3},
    {'label': 'Unstick', 'style': 'grey', 'show': 'unstick', 'row': 3},
    {'label': 'AA reload', 'style': 'grey', 'commands': ['lua r autoattack'], 'row': 4},
    {'label': 'Update Addons', 'style': 'grey', 'show': 'update', 'row': 4},
    {'label': 'Clean up', 'style': 'grey', 'show': 'clean', 'row': 4},
    {'label': 'Disband', 'style': 'red', 'farm': 'disband', 'row': 4},   # v1.45.1 (Mark, 01-02 09:42): by Shutdown, red
    {'label': 'Shutdown', 'style': 'red', 'show': 'shutdown', 'row': 4},
]
DEFAULTS = {
    'token': '', 'channel': 'ffxi-bridge', 'characters': [],
    # treated like your own characters when they are logged in on this PC: alerts and farm buttons
    'farmers': ['Shadowhammer', 'Mythrandiir', 'Vayne', 'Scracheebrat'],
    'allowed_users': [],    # Discord user IDs that may press buttons, besides the bot's owner
    'owner_allowed': True,  # the bot's owner may press buttons / gets the alerts
    'alerts': True, 'alerts_off': [],   # kinds you don't want: start, item, idle, gone, back, dead, full, stop,
                                          # visitant, tell, drop, stuck, ep, low, reraise, party, plate, gear, vorseal, menu,
                                          # memory
    'alerts_silent': ['start', 'item', 'back', 'low', 'plate'],   # these come without a sound
    'low': {'prism_powder': 12, 'silent_oil': 12, 'red_curry': 4},   # "low" alert: this many or fewer left
    'alert_users': [],  # IDs that get alerts by DM (empty: the bot's owner)
    'summary': '08:00',     # the morning summary DM: when, on this PC's clock ('' = none)
    'auto_portrait': True,  # take a portrait by itself (one a job) when the character stands idle
    # shorter names for the top of the card; add your own
    'nicknames': {'Mythrandiir': 'Myth', 'Scracheebrat': 'Scrach', 'Shadowhammer': 'Shadow'},
    'places': {"King Ranperre's Tomb": 'the Tomb', 'Mog Garden': 'the Mog Garden'},
    'clear_minutes': 10,    # answers only you can see are deleted after this long (14 at most, 0 = never)
    'show_gil': False, 'card_seconds': 15, 'buttons': None,
    # v1.16.0: AutoAttack's learning from every PC back to the one that builds the releases
    'learn_channel': 'aa-learnings',   # a private channel only the bot can see
    'learn_keeper': 'MarksPC',         # the PC that keeps what comes in there and builds the releases
    'learn_sync_dir': '',              # its folder for that ('' = autoattack/data/sync)
    'share_di': True,                  # v1.29.0: post Domain Invasion news there
    'share_logs': True,                # v1.39.0: send AutoAttack's log files there
    'fun_words': True,                 # v1.44.0: Chillin, Poking the neighbors, Watching the clouds ...
    'share_configs': True,             # v1.43.0: and copies of aa_config.lua / ItemTable files, to be reviewed
}
# v1.16.0 (Mark, 12-30 16:28: "a way to get all the learnings from Joe and Bugsy's PCs for auto attack
# back to my PC ... mob locations, NM spawn timers, and IDs ... navigation points and tricks to get out
# of stuck areas"): every PC posts what its AutoAttack learned (autoattack/data/sync + the NM log) to
# #aa-learnings once an hour when it changed; the one that builds the releases (learn_keeper) takes every
# new post there into its own autoattack/data/sync -- the next release ships it.
# v1.39.1 (Mark, 01-01 12:52: "stop the OneDrive loading because no one else is using it"): that folder was
# in OneDrive before; what is newer there is still brought over (until AutoAttack v10.00 runs).
# Only these file names are taken, none bigger than 2 MB; nothing in them is run.
LEARN_OLD = r'C:\Users\thryd\OneDrive\Games\FFXI\mob data sync'
# v1.41.0 (Mark, 01-01 15:15: "We want all the trail files from all the clients to be sent to the AA learnings, and then
# Mark's PC to pull them down and integrate them"): trails_<char>_<zone>.txt (AutoAttack 10.03+: the ground walked, in 3D)
LEARN_OK = re.compile(r'^(mobs_[A-Za-z]+_\d+\.lua|npcs_[A-Za-z]+_\d+\.txt|nav_[A-Za-z]+\.lua|navlearn_[A-Za-z]+\.lua|routes_[A-Za-z]+\.lua|nmlog_[A-Za-z0-9-]+_\d+\.txt|trails_[A-Za-z]+_\d+\.txt)$')
LEARN_FULL = 86400   # v1.41.0: only the files that changed go; all of them once a day (a lost post heals)
# v1.42.0 (Mark, 01-01 15:30: "do all of that" -- "NM sighting logs: send only new lines"): the NM watch logs
# (autoattack/data/nm_log/<zone>.txt) only grow -- only what was added goes, as nmpart_<PC>_<zone>_<start>.txt;
# the release PC adds it to nm_log/nmlog_<PC>_<zone>.txt (whole again once a day)
NM_PART = re.compile(r'nmpart_([A-Za-z0-9-]+)_(\d+)_(\d+)\.txt')
LEARN_EVERY = 3600
# v1.39.0 (Mark, 01-01 12:45: "take the log files from the friends clients and load them into the AA Learnings
# channel so that Mark's PC can download them ... light and not too heavy"): every 15 min only what was written
# since the last post, as aalog_<PC>_<char>_<date>_<where it starts in the file>.log. Little new: once an hour.
# The release PC puts the parts together in <sync folder>/logs/<char>/, a month of them. Text only, never run.
LOG_EVERY, LOG_LITTLE = 900, 30000
LOGS_ACTS, LOGS_ASKED, LOGS_THERE = ('b:sendlogsnow', 'b:logs'), ', asked for now', ' ✅ on '   # v1.40.0: Send logs now
LOG_FILE = re.compile(r'aa_([A-Za-z]+)_(\d{4}-\d\d-\d\d)\.log')
LOG_PART = re.compile(r'aalog_([A-Za-z0-9-]+)_([A-Za-z]+)_(\d{4}-\d\d-\d\d)_(\d+)\.log')
LOG_MOST, LOG_POST = 4 * 1024 * 1024, 12 * 1024 * 1024   # bytes of one log / of all logs in one post


# v1.43.0 (Mark, 01-01 15:32: "have clients send a copy of aa_config.lua file so that claude can review them", 15:35
# "everyones seperate ItemTable_xxxx file just for reviewing, but not touching"): as conf_<PC>_<file>, when changed.
# The release PC keeps them in <sync folder>/configs/<PC>/ (and the one before, .before). Nothing ever loads them
# from there, no release takes them, and they never go back to anybody.
CONF = re.compile(r'conf_([A-Za-z0-9-]+)_((?:aa_config|ItemTable(?:_[A-Za-z]+)?)\.lua)')


def own_configs(addons):
    """[(path, name)] of this PC's own settings files: AutoAttack's and GardenHelper's item tables."""
    l = [os.path.join(addons, 'autoattack', 'aa_config.lua')] + sorted(glob.glob(os.path.join(glob.escape(os.path.join(addons, 'GardenHelper')), 'ItemTable*.lua')))
    return [(p, os.path.basename(p)) for p in l if os.path.isfile(p) and CONF.fullmatch('conf_x_' + os.path.basename(p))]


def keep_config(sync, pc, name, b):
    p = os.path.join(sync, 'configs', pc, name)
    try:
        with open(p, 'rb') as f:
            if f.read() == b:
                return False
        os.replace(p, p + '.before')
    except FileNotFoundError:
        os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(b)
    return True


def log_parts(folder, sent, now):
    """What is new in AutoAttack's logs: [(char, date, start, bytes)], and {file: where the next part starts}.
    sent: that dict from the last time, None the first time (then only today's logs)."""
    day = lambda t: time.strftime('%Y-%m-%d', time.localtime(t))
    first, upto, parts, total = day(now if sent is None else now - 3 * 86400), {}, [], 0
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return [], dict(sent or {})
    for n in names:
        m = LOG_FILE.fullmatch(n)
        if not m or m.group(1) == 'NoChar' or m.group(2) < first:
            continue
        at = (sent or {}).get(n, 0)
        try:
            size = os.path.getsize(os.path.join(folder, n))
            if size < at:   # started again
                at = 0
            upto[n] = at
            if size == at or total >= LOG_POST:
                continue
            start = max(at, size - LOG_MOST)   # very much at once: the newest part
            with open(os.path.join(folder, n), 'rb') as f:
                f.seek(start)
                b = f.read(size - start)
        except OSError:
            continue
        b = b[:b.rfind(b'\n') + 1]   # whole lines
        if b:
            parts.append((m.group(1), m.group(2), start, b))
            upto[n], total = start + len(b), total + len(b)
    return parts, upto


def keep_logs(folder, pc, parts):
    """The release PC: adds the parts to <folder>/<char>/aa_<char>_<date>_<PC>.log. parts.json says how far each
    log is, so a part that comes twice is not added twice; what never came is said in the log."""
    book = os.path.join(folder, 'parts.json')
    have = load_json(book, {}) if parts else {}
    for char, date, start, b in parts:
        n = 'aa_%s_%s_%s.log' % (char, date, pc)
        at = have.get(n, 0)
        if start == 0 and at and len(b) < at:   # the log was started again there
            with open(os.path.join(folder, char, n), 'rb') as f:
                if f.read(200) != b[:200]:
                    at = 0
        if start + len(b) <= at:
            continue
        os.makedirs(os.path.join(folder, char), exist_ok=True)
        with open(os.path.join(folder, char, n), 'ab') as f:
            if start > at:
                f.write(b'-- %d bytes not received --\r\n' % (start - at))
            f.write(b[max(0, at - start):])
        have[n] = start + len(b)
        save_json(book, have)


def keep_nm(folder, pc, zone, start, b):
    """v1.42.0, the release PC: an NM log part into <folder>/nmlog_<PC>_<zone>.txt (start 0 = the whole file)."""
    os.makedirs(folder, exist_ok=True)
    p = os.path.join(folder, 'nmlog_%s_%s.txt' % (pc, zone))
    at = os.path.getsize(p) if os.path.exists(p) else 0
    if start == 0:
        with open(p, 'wb') as f:
            f.write(b)
        return
    if start + len(b) <= at:
        return
    with open(p, 'ab') as f:
        if start > at:
            f.write(b'-- %d bytes not received --\r\n' % (start - at))
        f.write(b[max(0, at - start):])


def old_logs(folder, now, days=31):
    """Mark, 01-01 12:44: "one month of log files": older ones of the put-together logs go."""
    first = time.strftime('%Y-%m-%d', time.localtime(now - days * 86400))
    gone = set()
    for p in glob.glob(os.path.join(glob.escape(folder), '*', 'aa_*.log')):
        m = re.fullmatch(r'aa_[A-Za-z]+_(\d{4}-\d\d-\d\d)_[A-Za-z0-9-]+\.log', os.path.basename(p))
        if m and m.group(1) < first:
            os.remove(p)
            gone.add(os.path.basename(p))
    if gone:
        book = os.path.join(folder, 'parts.json')
        save_json(book, {k: v for k, v in load_json(book, {}).items() if k not in gone})


def from_onedrive(old, sync):
    """v1.39.1: learnings that are newer in the old OneDrive folder: copied over, nothing is deleted there."""
    n = 0
    for sub in ('', 'nm_log'):
        try:
            names = os.listdir(os.path.join(old, sub))
        except OSError:
            continue
        for x in names:
            a, b = os.path.join(old, sub, x), os.path.join(sync, sub, x)
            if LEARN_OK.match(x) and (not os.path.exists(b) or os.path.getmtime(a) > os.path.getmtime(b) + 2):
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(a, b)
                n += 1
    return n


PORTRAITS = os.path.join(DATA, 'portraits')   # <Name>_<JOB>.png or <Name>.png; your own picture works too
GEAR_SETS = {'now': 'Wearing now', 'tp': 'TP', 'ws': 'Weapon skill', 'idle': 'Idle'}
NO_PIL = 'Pictures need Pillow. In the bot\'s folder run: py -3 -m pip install pillow'
PIL_OK = True
log = logging.getLogger('bridge')


# --- files -------------------------------------------------------------------
def decode(b):
    for enc in ('utf-8', 'cp932'):   # FFXI text is Shift-JIS
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode('utf-8', 'replace')


def load_json(path, default):
    try:
        with open(path, 'rb') as f:
            return json.loads(decode(f.read()).lstrip('\ufeff'))
    except FileNotFoundError:
        return default


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


class Game:
    """Bridge's files on this PC."""

    def __init__(self, data):
        self.data, self.last, self.pos, self.items, self.kinds, self.notes = data, {}, {}, None, None, None
        self.mog_logs = {}   # name -> its last Moglophone, out of the logs

    def statuses(self):
        d = os.path.join(self.data, 'status')
        for fn in (os.listdir(d) if os.path.isdir(d) else ()):
            if fn.endswith('.json'):
                try:   # Bridge may be half way through writing it: keep the one before
                    s = load_json(os.path.join(d, fn), None)
                    if isinstance(s, dict) and re.fullmatch(r'[A-Za-z]+', str(s.get('name'))):
                        self.last[s['name']] = s
                except (ValueError, OSError):
                    pass
        return self.last

    def who(self, name, now):
        """Who is logged in when this one is not: a mule on this PC. None = nobody, or two at once."""
        st = self.statuses()
        if name in st and age(st[name], now) <= FRESH:
            return None
        on = [n for n, s in st.items() if n != name and age(s, now) <= FRESH]
        if len(on) > 1:   # one just left for the other; Bridge writes every 5 s
            on = [n for n in on if age(st[n], now) <= 12]
        return on[0] if len(on) == 1 else None

    def outs(self):
        """The size of every character's answers file."""
        d = os.path.join(self.data, 'out')
        return {fn[:-4]: self.out_size(fn[:-4]) for fn in (os.listdir(d) if os.path.isdir(d) else ()) if fn.endswith('.txt')}

    def _p(self, sub, name):
        return os.path.join(self.data, sub, name + '.txt')

    def out_size(self, name):
        try:
            return os.path.getsize(self._p('out', name))
        except OSError:
            return 0

    def tail(self, kind, name):
        """New lines of tells_<name>.txt / drops_<name>.txt since the last look (nothing the first time)."""
        p = os.path.join(self.data, '%s_%s.txt' % (kind, name))
        try:
            size = os.path.getsize(p)
            pos = self.pos.get(p, size)
            self.pos[p] = size
            if size <= pos:
                return []
            with open(p, 'rb') as f:
                f.seek(pos)
                return [l.split('|') for l in decode(f.read(size - pos)).splitlines() if '|' in l]
        except OSError:
            self.pos[p] = 0
            return []

    def screens(self):
        """The png screenshots there are: {path: time}."""
        root, res = os.path.normpath(os.path.join(self.data, '..', '..', '..')), {}
        for d in ('screenshots', 'Screenshots', 'screenshot'):
            d = os.path.join(root, d)
            if os.path.isdir(d):
                for fn in os.listdir(d):
                    if fn.lower().endswith('.png'):
                        res[os.path.normcase(os.path.join(d, fn))] = os.path.getmtime(os.path.join(d, fn))
        return res

    def item_names(self):
        """Item id -> (short name, long name), from Windower's own list, read once."""
        if self.items is None:
            self.items = {}
            try:
                with open(os.path.join(self.data, '..', '..', '..', 'res', 'items.lua'), 'rb') as f:   # line by line: the whole text at once took 40 MB
                    for m in filter(None, (re.search(r'\{id=(\d+),en="((?:[^"\\]|\\.)*)"(?:.*?enl="((?:[^"\\]|\\.)*)")?', l.decode('utf-8', 'replace')) for l in f)):
                        self.items[int(m.group(1))] = (m.group(2).replace('\\"', '"'), (m.group(3) or m.group(2)).replace('\\"', '"'))
            except OSError:
                self.items = None
                return {}
        return self.items

    def item_kinds(self):
        """Item id -> (category, flags), from the same list, read once."""
        if self.kinds is None:
            try:
                with open(os.path.join(self.data, '..', '..', '..', 'res', 'items.lua'), 'rb') as f:
                    self.kinds = {int(m.group(1)): (sys.intern(m.group(2).decode()), int(m.group(3))) for m in (
                        re.search(rb'\{id=(\d+),.*?category="(\w+)".*?flags=(\d+)', l) for l in f) if m}
            except OSError:
                return {}
        return self.kinds

    def table_path(self):
        """GardenHelper's item table: characters.lua names it, else ItemTable.lua."""
        gh = os.path.join(self.data, '..', '..', 'GardenHelper')
        try:
            with open(os.path.join(gh, 'characters.lua'), 'rb') as f:
                m = re.search(r"""^\s*item_table\s*=\s*['"]([\w .-]+\.lua)['"]""", decode(f.read()), re.M)
        except OSError:
            m = None
        return os.path.join(gh, m.group(1) if m else 'ItemTable.lua')

    def when_full(self):
        """Does this PC's GardenHelper know drop_when_full (v2.62)?"""
        try:
            with open(os.path.join(self.data, '..', '..', 'GardenHelper', 'inv.lua'), 'rb') as f:
                return b'drop_when_full' in f.read()
        except OSError:
            return False

    def item_table(self, name):
        """(id -> its rule for this character, auto_drop), or (None, why)."""
        try:
            with open(self.table_path(), 'rb') as f:
                text = decode(f.read())
        except OSError as e:
            return None, "GardenHelper's item table could not be read (%s)" % os.path.basename(e.filename or 'file')
        res, mine = {}, {}
        for m in re.finditer(r'^[ \t]*\[(?:(\d+)|"(\d+):(\w+)")\]\s*=\s*\{(.*)\}', text, re.M):
            r = {k: a or b for k, a, b in re.findall(r'\b(\w+)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([\w.]+))', m.group(4))}
            if m.group(1):
                res[int(m.group(1))] = r
            elif m.group(3).lower() == name.lower():
                mine[int(m.group(2))] = r
        for i, r in mine.items():   # this character's own line wins, field by field
            res[i] = {**res.get(i, {}), **r}
        return res, re.search(r'^\s*auto_drop\s*=\s*true', text, re.M) is not None

    def edit_table(self, name, want):
        """Changes lines of the item table. want: id -> {field: value, None = take it out} with
        'name' for a new line, or the line to put back (None = no line). Returns the lines as they
        were. GardenHelper reads the file again before every step."""
        path = self.table_path()
        with open(path, 'rb') as f:
            text = f.read().decode('latin-1')   # byte for byte
        nl, before = '\r\n' if '\r\n' in text else '\n', {}
        # a copy of each day's first state
        keep = os.path.join(self.data, 'item_table_backups', time.strftime('%Y-%m-%d ') + os.path.basename(path))
        if not os.path.exists(keep):
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            with open(keep, 'wb') as f:
                f.write(text.encode('latin-1'))

        def put(line, k, v):
            field = r'(,?\s*)\b%s(\s*=\s*)(?:"(?:[^"\\]|\\.)*"|[\w.]+)' % k
            if v is None:
                return re.sub(field, '', line, count=1)
            v = str(v).lower() if isinstance(v, bool) else str(v) if isinstance(v, int) else '"%s"' % v
            if re.search(field, line):
                return re.sub(field, lambda m: m.group(1) + k + m.group(2) + v, line, count=1)
            return re.sub(r'\s*\}(,?\s*)$', lambda m: ', %s = %s}%s' % (k, v, m.group(1)), line, count=1)
        for i, new in want.items():
            m = (re.search(r'^[ \t]*\["%d:%s"\][ \t]*=[ \t]*\{[^\r\n]*' % (i, re.escape(name)), text, re.M | re.I)
                 or re.search(r'^[ \t]*\[%d\][ \t]*=[ \t]*\{[^\r\n]*' % i, text, re.M))
            before[i] = m.group(0) if m else None
            if isinstance(new, dict):
                line = m.group(0) if m else ('        [%d] = {name = "%s", type = "", action = "", mail_to = "", min_mail = 1, min_save = 0, mail_cap = 0, '
                                             'store_bag = "", PullFromBags = false},' % (i, new['name'].replace('\\', '').replace('"', '\\"')))
                for k, v in new.items():
                    if k != 'name':
                        line = put(line, k, v)
            else:
                line = new
            if m:
                text = text[:m.start()] + (line if line is not None else '') + text[m.end() + (len(nl) if line is None else 0):]
            elif line is not None:
                at = re.search(r'^[ \t]*items[ \t]*=[ \t]*\{[^\r\n]*', text, re.M)
                if not at:
                    raise ValueError('no "items = {" in the item table')
                text = text[:at.end()] + nl + line + text[at.end():]
        tmp = path + '.bridge'
        with open(tmp, 'wb') as f:
            f.write(text.encode('latin-1'))
        for n in range(10):
            try:
                os.replace(tmp, path)
                return before
            except PermissionError:   # GardenHelper reads it right now
                if n == 9:
                    raise
                time.sleep(0.2)

    def advice(self):
        """Item id -> (K keep / S worth selling / M maybe / J junk, why), from item_notes.txt."""
        if self.notes is None:
            try:
                with open(os.path.join(self.data, '..', 'item_notes.txt'), 'rb') as f:
                    self.notes = {int(m.group(1)): m.groups()[1:] for m in re.finditer(r'^(\d+)\|([KSMJ])\|([^\r\n]*)', decode(f.read()), re.M)}
            except OSError:
                return {}
        return self.notes

    def inventory(self, name, s, farms=''):
        """Everything in the main inventory and the treasure pool, what GardenHelper does with it and
        what Claude advises: a list of dicts; or None and why."""
        table, auto = self.item_table(name)
        if table is None:
            return None, auto
        names, kinds, notes = self.item_names(), self.item_kinds(), self.advice()
        if not names or not kinds:
            return None, "Windower's item list could not be read"

        def ids(k):
            return [tuple(map(int, x.split(':'))) for x in str(s.get(k) or '').split(',') if re.fullmatch(r'\d+:\d+', x)]
        res, bag, pool = [], dict(ids('bag')), dict(ids('pool'))
        farms = plain(farms)
        worn = {i for g in (s.get('gear') or {}).values() if isinstance(g, dict) for i in g.values()}
        for i in dict.fromkeys([*pool, *bag]):
            if i not in names:
                continue
            r, (cat, flags) = table.get(i, {}), kinds.get(i, ('', 0))
            x = {'id': i, 'name': names[i][0], 'n': bag.get(i, 0), 'pool': pool.get(i, 0), 'action': r.get('action', '').lower(), 'was': r.get('drop_was', ''),
                 'full': r.get('drop_when_full') == 'true', 'to': r.get('mail_to', ''), 'min': r.get('min_mail', '1'), 'keep': r.get('min_save', '0'),
                 'bag': r.get('store_bag', '').strip().lower(), 'pull': r.get('PullFromBags') == 'true', 'gear': cat in ('Armor', 'Weapon'),
                 'kind': LOOT.get(r.get('type'), r.get('type') or ('Gear' if cat in ('Armor', 'Weapon') else 'Everything else')), 'flags': flags}
            verdict, why = notes.get(i, ('?', ''))
            gear, rare = cat in ('Armor', 'Weapon'), flags & (RARE | EX)
            if i in worn:
                rec = 'save', 'you wear it'
            elif i in SUPPLIES:
                rec = 'save', 'your supplies'
            elif any(len(plain(n)) > 3 and plain(n) in farms for n in names[i]):
                rec = 'save', 'your farm is after it'
            elif x['action'] in ('save', 'send') and not x['full'] and verdict != 'J':   # chosen by you, and no junk
                rec = x['action'], why
            elif verdict == 'K' or why.startswith('keep'):
                rec = 'save', why
            elif rare or gear and verdict in 'S?':
                rec = 'save', ('Rare/Ex, may be hard to get back' if rare else 'gear, look at it first') + ('. ' + why if why else '')
            elif verdict == '?':
                rec = '', 'no advice'
            else:
                rec = {'S': 'sell', 'M': 'full', 'J': 'drop'}[verdict], why
            x['rec'], x['why'] = rec[0], rec[1].replace('NPC pays about', 'NPC')
            # asked about once more before it is dropped / sold
            dear = rec[0] == 'save' and x['action'] != 'save' or i in worn or i in SUPPLIES or verdict == 'K' or 'farm is after' in rec[1]
            x['careful'] = {'drop': bool(rare or gear or dear), 'sell': dear}
            x['now'] = ('full' if x['full'] else x['action'])
            res.append(x)
        # no rule first, then where the advice is another, then the rest
        return sorted(res, key=lambda x: (x['now'] != '', x['rec'] in ('', x['now'], x['action']), x['name'].lower())), auto

    def augments(self, name):
        """Item id -> augments, from findAll's gear log (//find gear save); None when you have
        several of that item with different ones."""
        res = {}
        try:
            with open(os.path.join(self.data, '..', '..', 'findAll', 'gearlog', name + '.lua'), 'rb') as f:
                text = decode(f.read())
        except OSError:
            return res
        for l in text.splitlines():
            m = re.search(r'\bid=(\d+)', l)
            if m:
                a = re.search(r'augments=\{(.*?)\}', l)
                a = [x.replace('\\"', '"') for x in re.findall(r'"((?:[^"\\]|\\.)*)"', a.group(1))] if a else []
                i = int(m.group(1))
                res[i] = a if i not in res or res[i] == a else None
        return res

    def plates(self):
        """The Sortie plate timers: name -> (has the shiny one, entered at, a new one is ready at,
        Ruspix's plate: None or (how full 0..1, full at, exact)). From FindAll, and what Bridge read
        in the game (data/plates, exact for Ruspix's); the later entry counts."""
        d, res = os.path.join(self.data, '..', '..', 'findAll', 'platelog'), {}
        names = set()
        for folder in (d, os.path.join(self.data, 'plates')):   # either is enough
            if os.path.isdir(folder):
                names.update(os.path.splitext(x)[0] for x in os.listdir(folder) if x.lower().endswith(('.lua', '.txt')))
        for n in names:
            try:
                with open(os.path.join(d, n + '.lua'), 'rb') as f:
                    t = decode(f.read())
            except OSError:
                t = ''
            m = re.search(r'^\s*entered = (\d+)', t, re.M)
            shiny = bool(re.search(r'^\s*shiny = true', t, re.M))
            entered = int(m.group(1)) if m else 0
            own = {}
            try:
                with open(os.path.join(self.data, 'plates', n + '.txt')) as f:
                    own = {k: int(v) for k, v in re.findall(r'^(\w+)=(\d+)', f.read(), re.M)}
            except OSError:
                pass
            e, charge, ruspix = own.get('entered', 0), own.get('charge'), None
            if charge is not None and e:
                if entered > e + 60:   # into Sortie while Bridge wasn't there: what it got then
                    charge = min(72000, charge + max(0, entered - e - 72000) / 5)
                    e = entered
                ruspix = charge, e + 72000, True
            elif re.search(r'^\s*ruspix = true', t, re.M) and (r := re.search(r'^\s*ready = (\d+)', t, re.M)):
                h = re.search(r'^\s*excess = ([\d.]+)', t, re.M)
                ruspix = float(h.group(1)) * 720 if h else 0, int(r.group(1)), False
            if ruspix:
                c, start, exact = ruspix
                ruspix = min(1, (c + max(0, time.time() - start) / 5) / 72000), int(start + max(0, 72000 - c) * 5), exact
            entered = max(entered, e)
            if entered or shiny:
                res[n] = shiny, entered, entered + 72000 if entered else 0, ruspix
        return res

    def moglophones(self, names=()):
        """v1.46.0 (Mark, 01-02 09:52): name -> (has one, the next one is ready at, exact). 20 h after the last one was
        picked up: from Bridge (data/plates), or for one from before Bridge v1.46, once, from the logs."""
        d, res = os.path.join(self.data, 'plates'), {}
        names = set(names) | {os.path.splitext(x)[0] for x in (os.listdir(d) if os.path.isdir(d) else ()) if x.endswith('.txt')}
        for n in names:
            own = {}
            try:
                with open(os.path.join(d, n + '.txt')) as f:
                    own = {k: int(v) for k, v in re.findall(r'^(\w+)=(\d+)', f.read(), re.M)}
            except OSError:
                pass
            got, lost = own.get('moggot', 0), own.get('moglost', 0)
            if not got:
                if n not in self.mog_logs:
                    self.mog_logs[n] = self.mog_from_logs(n)
                got = self.mog_logs[n]
            if got:
                res[n] = got > lost, got + 72000, True
            elif own.get('mogready'):
                res[n] = False, own['mogready'], False
        return res

    def mog_from_logs(self, name):
        """When the last Moglophone was picked up, out of the chat log or AutoAttack's log of the last two days; 0 = not there."""
        root = os.path.join(self.data, '..', '..', '..')
        for back in (0, 1):
            day = time.localtime(time.time() - back * 86400)
            for path, rx in ((('logs', time.strftime(name + '_%Y.%m.%d.log', day)), rb'^\W*(\d\d:\d\d:\d\d)\W+Obtained key item: [Mm]oglophone\.'),
                             (('addons', 'autoattack', 'data', 'logs', time.strftime('aa_' + name + '_%Y-%m-%d.log', day)),
                              rb'^(\d\d:\d\d:\d\d)\S* .*NAV: learned how to buy moglophone from')):
                try:
                    with open(os.path.join(root, *path), 'rb') as f:
                        hits = re.findall(rx, f.read(), re.M)
                except OSError:
                    continue
                if hits:
                    at = time.mktime(time.strptime(time.strftime('%Y-%m-%d ', day) + hits[-1].decode(), '%Y-%m-%d %H:%M:%S'))
                    return int(at) if at <= time.time() else 0
        return 0

    def own_gear(self, name):
        """Is there anything to compare its gear with?"""
        return os.path.isfile(os.path.join(self.data, 'bags_%s.json' % name))

    def out_since(self, name, pos):
        try:
            with open(self._p('out', name), 'rb') as f:
                f.seek(pos)
                return decode(f.read()).splitlines()
        except OSError:
            return []

    def send(self, name, commands):
        os.makedirs(os.path.join(self.data, 'inbox'), exist_ok=True)
        with open(self._p('inbox', name), 'ab') as f:   # the game's own encoding (a tell)
            f.write(('\n'.join(commands) + '\n').encode('cp932', 'replace'))

    def typed(self, text):
        """A typed command: no //, 'farm ...' works without aa, farm di is AA's farm beads."""
        c = re.sub(r'^/+', '', text.strip())
        if re.match(r'farm\b', c, re.I):
            c = 'aa ' + c
        if re.fullmatch(r'aa farm (di|beads ?1)', c, re.I):
            c = 'aa farm beads'
        return c

    def withdraw(self, name, commands):
        """Takes commands back that Bridge never read, so they can't run hours later."""
        p, block = self._p('inbox', name), '\n'.join(commands) + '\n'
        try:
            block = block.encode('cp932', 'replace')
            with open(p, 'rb') as f:
                s = f.read()
            if block not in s:
                return False
            with open(p, 'wb') as f:
                f.write(s.replace(block, b'', 1))
            return True
        except OSError:
            return False


# item flags
NOSALE, NODELIVERY, ACCOUNT, EX, RARE = 0x1000, 0x2000, 0x10, 0x4000, 0x8000
# where GardenHelper's org step can put things
BAGS = {'case': 'Mog Case', 'satchel': 'Mog Satchel', 'sack': 'Mog Sack', 'safe': 'Mog Safe', 'safe2': 'Mog Safe 2', 'storage': 'Storage', 'locker': 'Mog Locker',
        'inventory': 'Inventory (stays on you)', 'wardrobe': 'Wardrobe', **{'wardrobe%d' % n: 'Wardrobe %d' % n for n in range(2, 9)}}
RULES = {'save': ('💾', 'Save'), 'sell': ('💰', 'Sell'), 'drop': ('🗑️', 'Drop'), 'full': ('🎒', 'Drop when full'), 'send': ('✉️', 'Send'),
         'ignore': ('🚫', 'left alone'), '': ('❔', 'no rule')}
# GardenHelper's item types, in plain words
LOOT = {'Leather': 'Hides and leather', 'Cook': 'Meat, eggs and other cooking', 'Bone': 'Bones, shells and claws', 'Alchemy': 'Alchemy',
        'Cloth': 'Cloth and thread', 'Wood': 'Logs and lumber', 'Smith': 'Ore and metal', 'Gold': 'Gold, silver and gems', 'Food': 'Food',
        'Fish': 'Fish', 'Fish_stackable': 'Fish', 'Fish_unstackable': 'Fish', 'Medicine': 'Medicine', 'Seeds': 'Seeds and plants',
        'Crystals': 'Crystals', 'Geode': 'Geodes and fewells', 'Scroll': 'Scrolls', 'Weapon': 'Gear', 'Armor': 'Gear', 'Gear': 'Gear'}
# Prism Powder, Silent Oil, Red Curry Bun (+1), Instant Reraise III, Instant Warp: never junk
SUPPLIES = {4164, 4165, 5759, 5765, 6697, 4181}


def bag_name(b):
    return 'the first bag with room' if b == 'bag_order' else BAGS.get(b, b)


def plain(text):
    """Letters and digits only, the way GardenHelper compares item names."""
    return re.sub(r'[^a-z0-9]', '', str(text or '').lower())


def age(s, now):
    return now - (s.get('updated') or 0)


def bad_command(c):
    """Bridge checks its own allow list; this keeps a line from being more than one command."""
    return not c.strip() or len(c) > 200 or re.search(r'[;\x00-\x1f\x7f]', c) is not None


def farm_info(s, now):
    """What AA's farm lines say: running, how old, the farm to restart, steps."""
    lines = s.get('aa_farm') or []
    if not lines:
        return None
    m = re.match(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (not )?running', lines[0])
    if not m:
        return None
    text = [l.strip() for l in lines[1:]]
    t = time.mktime(time.strptime(m.group(1), '%Y-%m-%d %H:%M:%S'))
    f = {'running': not m.group(2), 'at': t, 'age': now - t, 'farm': None, 'lines': text}
    if ((s.get('farm_end') or {}).get('at') or 0) > t:   # v1.45.0: AA writes its file every 30 s only
        f['running'] = False

    def find(rx):
        return next((x for x in (re.search(rx, l) for l in text) if x), None)
    f['di'] = bool(re.search(r'running beads\s*$', lines[0]) or find(r'farm beads (not )?running'))
    h = find(r'farm loop (.+?) -- (\d+) of (\d+) steps done')
    if h:
        f.update(item=h.group(1), farm=h.group(1), done=int(h.group(2)), total=int(h.group(3)))
        w = find(r': have (\d+)(?: of (\d+))?\.$')
        if w:
            f['have'] = int(w.group(1))
            if w.group(2):
                f['want'] = int(w.group(2))
                f['farm'] += ' ' + w.group(2)
        k = re.search(r'\), (.+?) pop (\d+)/(\d+);', h.string)
        if k:
            f.update(nm=k.group(1), got=int(k.group(2)), need=int(k.group(3)))
    n = find(r'^now: step \d+ of \d+ -- (.+?) \([^()]*\), \w+ in[,;]')
    if n:
        f['now'] = n.group(1)
    g = find(r'to get: (.+?)\.$')
    if g:
        f['missing'] = g.group(1).split(', ')
    d = find(r'^still to do: (.+?)\.$')
    if d:
        f['next'] = d.group(1).split(', ')
    e = find(r'^loop done in (about|at least) (\w+)')
    if e:
        f.update(eta=minutes(e.group(2)), eta_text=e.group(2), eta_min=e.group(1) == 'at least')
    q = find(r'; all \d+: about (\w+)')
    if q:
        f['all'] = q.group(1)
    h = HOLD.get(s.get('name'))
    if h and h['item'] == f.get('item'):
        if h['on'] and f['running']:
            f.update(hold=h['on'], done=f['total'], got=f.get('need', 0))
        f['last_drop'] = h['drop']
    return f


# v1.18.2: the last step of a loop. Popping the NM uses up the key items, so AutoAttack counts the
# next loop from then on; here the loop stays at 100% until the NM's step is over and what it
# dropped is in the bag. name -> {item, on: None / 'fight' / 'count', have, drop, ...}
HOLD = {}


def watch_pops(statuses, now, names):
    """names: item id -> its names, for what is still in the treasure pool."""
    for n, s in statuses.items():
        if age(s, now) > FRESH:
            continue
        f = farm_info(s, now)
        if not (f and f['running'] and f['age'] < 90 and f.get('item') and f.get('need')):
            if n in HOLD:
                HOLD[n]['on'] = None
            continue
        h = HOLD.get(n)
        if not h or h['item'] != f['item']:
            h = HOLD[n] = {'item': f['item'], 'on': None, 'have': f.get('have', 0), 'drop': None, 'done_at': None}
        raw = farm_info(dict(s, name=None), now)   # AA's own numbers
        popped = raw.get('now') == 'pop ' + raw['nm'] and raw['got'] < raw['need']   # AA only goes there with all of them
        if popped and h['on'] != 'fight':
            h.update(on='fight', have=raw.get('have', 0), done_at=None)
        elif h['on'] and not popped and raw.get('now'):
            if h['on'] == 'fight':
                h.update(on='count', since=now, done_at=None)
            pool = [int(x.split(':')[0]) for x in str(s.get('pool') or '').split(',') if re.fullmatch(r'\d+:\d+', x)]
            if any(plain(x) == plain(f['item']) for i in pool for x in names.get(i, ())) and now - h['since'] < 330:
                h['done_at'] = None   # lots are still out (5 min at most)
            else:
                h['done_at'] = h['done_at'] or now
                if raw['at'] >= h['done_at']:   # AA has counted since
                    h.update(on=None, drop=max(0, raw.get('have', 0) - h['have']))


def minutes(x):
    """AA's '1h05m' / '26m' as minutes."""
    m = re.fullmatch(r'(?:(\d+)h)?(\d+)m', x)
    return int(m.group(1) or 0) * 60 + int(m.group(2)) if m else 0


def first_up(x):
    return x[:1].upper() + x[1:]


def di_text(f):
    """AutoAttack's lines about the bead farm, in Mark's words (12-31), without saying one thing twice."""
    out, going = [], None
    for l in f['lines']:
        m = re.search(r'farm beads (?:running|not running) -- (.+?); (\d+) escha beads from (\d+) dragons? \((\d+)/h\)', l)
        if m:
            out.append('Farm DI%s: %s\n%s beads from %s dragon%s (%s/hr)' % (' running' if f['running'] else '', m.group(1), format(int(m.group(2)), ','), m.group(3), '' if m.group(3) == '1' else 's', format(int(m.group(4)), ',')))
            continue
        m = re.match(r'going for: (.+?) \((\w+)\)\.$', l)
        if m:
            going = m.group(1)
            how = {'warn': 'about to appear', 'adds': 'its adds are up'}.get(m.group(2))
            out.append('Going for: ' + going + (' (%s)' % how if how else ''))
            continue
        m = re.match(r'next: (.+?) -- ', l)
        if m and m.group(1) == going:
            continue   # the same one again
        l = re.sub(r'; escha beads kept: \d+\.$', '', l)   # the beads are in the row below
        if l != 'dragons: none kept yet':
            out.append(first_up(l.rstrip('.')))
    return '\n'.join(out)


def farm_text(f, full=False):
    """The farm in a few lines (Discord markdown): on the card, and longer for a "show": "farm" button."""
    if f.get('di'):
        return di_text(f)[:900]
    if not f.get('item'):   # AA's wording changed, or a farm of another kind
        return '\n'.join(f['lines'])[:300]
    total = max(1, f['total'])
    pct = f['done'] * 100 // total
    n = (pct + 5) // 10
    out = ['🟩' * n + '⬛' * (10 - n) + ' **%d%%**' % pct]
    live = f['running'] and f['age'] < 90
    if live and f.get('hold'):
        out.append('⚔️ %s is popped' % f['nm'] if f['hold'] == 'fight' else '🎁 Counting the %s' % many(f['item']))
        out.append('🔑 %s pop **%d/%d**' % (f['nm'], f['got'], f['need']))
        return '\n'.join(out)
    if live:
        out[0] += ' · step %d of %d' % (min(f['done'] + 1, total), total)
        if f.get('now'):
            out.append('⚔️ ' + first_up(f['now']))
    else:
        out[0] += ' · %d of %d steps' % (f['done'], total)
    if f.get('need'):
        out.append('🔑 %s pop **%d/%d**' % (f['nm'], f['got'], f['need']))
        if full and f.get('missing'):
            out[-1] += ', still need: ' + ', '.join(f['missing'])
    if full and f.get('next'):
        more = len(f['next']) - 3
        out.append('📜 Next: ' + ', '.join(f['next'][:3]) + (' (+%d more)' % more if more > 0 else ''))
    if live:
        last = f.get('want') and f.get('have', 0) + 1 >= f['want']
        if f.get('eta') is None:
            out.append('⏳ Still learning how long this loop takes')
        else:
            out.append('⏳ **%s%s** left, %s <t:%d:t>' % (f['eta_text'], '+' if f['eta_min'] else '',
                                                        'farm done around' if last else 'next loop starts around', f['at'] + f['eta'] * 60))
        if f.get('all') and not last:
            out.append('🏁 All %d in about %s' % (f['want'], f['all']))
        if f.get('last_drop') is not None:
            out.append('🎁 Last %s: **%s** %s' % (f['nm'], f['last_drop'] or 'no', f['item'] if f['last_drop'] == 1 else many(f['item'])))
    return '\n'.join(out)


def place(s):
    return str(s.get('zone')).replace(' - ', ' ')


def many(item):
    return item if re.search(r'(s|x|ch|sh)$', item) else item + 's'


DI = ('di', 'bead', 'beads')


def farming(a):
    """The name of an aa farm that isn't a pop-item farm."""
    w = str(a.get('what') or '')
    return 'Domain Invasion' if w.lower() in DI else 'Tomb bats' if w == 'tomb' else w


def farm_title(f):
    if not f.get('item'):
        return 'Farming Domain Invasion' if f.get('di') else 'Farming'
    have = ' (currently %d%s)' % (f['have'], ' of %d' % f['want'] if f.get('want') else '') if 'have' in f else ''
    return 'Farming %s%s' % (many(f['item']), have)


def next_ml(s):
    x, r = s.get('exemplar') or {}, (s.get('rates') or {}).get('ep') or 0
    left = (x.get('need') or 0) - (x.get('have') or 0)
    if left <= 0 or not r:
        return ''
    m = int(left / r * 60)
    return '⬆️ Next Master Level: **%s** EP to go, about %s' % (short(left), '%d h %02d min' % (m // 60, m % 60) if m >= 60 else '%d min' % max(1, m))


def tomb_text(a):
    out = []
    if a.get('waiting'):
        out.append('⏳ Waiting for **%s**' % a['waiting'])
    if a.get('camp'):
        out.append('📍 Camp at (%s)' % a['camp'])
    elif a.get('note') and not a.get('waiting'):
        out.append('💬 ' + first_up(a['note']))
    if a.get('kills'):
        out.append('⚔️ **{:,}** kills · **%s** EP this run'.format(a['kills']) % short(a.get('ep') or 0))
    return out


def miasma_text(s):
    """v1.40.0 (Mark, 01-01 13:31: "how many miasma counteragents he has in stock ... in the farming section"):
    what you carry, while in Abyssea Attohwa (the only place they are for)."""
    n = s.get('counteragent')
    return '' if n is None else '\n🧪 Miasma Counteragents: **%d**%s' % (n, '' if n > 6 else ' ⚠️ running low' if n else ' ⚠️ none left')


# v1.45.0 (Mark, 01-02 09:22: "farm stopped XXXX ... it should include why it stopped and when it stopped")
END_WHY = (   # AutoAttack's words -> ours
    (r'done: (.+)', None), (r'//aa stop|aa farm stop|aa stop or aa farm stop', 'stopped by hand'),
    (r'aa stop', 'stopped by party chat or a tell'), (r'no visitant status', 'Visitant status ran out'),
    (r'zone change', 'you left the zone'), (r'crafting M\. Counteragent', 'to craft Miasmal Counteragents'),
    (r'(\d+) steps in a row did not work', r'\1 steps in a row did not work'))


def end_why(why):
    """(the farm reached its goal, why it ended)."""
    for rx, to in END_WHY:
        m = re.fullmatch(rx, why)
        if m:
            return to is None, m.group(1) if to is None else m.expand(to)
    return False, why


def end_line(at, why, done=False):
    return '%s **Farm %s** <t:%d:%s> (<t:%d:R>)%s' % ('🏁' if done else '🛑', 'completed' if done else 'stopped', at,
                                                     't' if time.time() - at < 72000 else 'f', at, ': ' + why[:200] if why else '')


def farm_end(s, f, on, now):
    """(what ended, its last numbers, the line that says when and why) of the last farm, or None."""
    e, a = s.get('farm_end') or {}, s.get('aa') or {}
    lost = None   # it ended without a word: (last word, what)
    if f and f['running'] and f['age'] >= 90:
        lost = f['at'], None
    if not on and a.get('mode') == 'farm' and (s.get('updated') or 0) > (lost or (0,))[0]:
        lost = s['updated'], farming(a)
    if lost and lost[0] > (e.get('at') or 0) + 60:
        return lost[1], '', end_line(lost[0], 'AutoAttack went silent (game closed or addon unloaded?)' if on else 'the game was closed')
    if e.get('at'):
        done, why = end_why(str(e.get('why')))
        pop = f and not f.get('di') and plain(f.get('item') or '') == plain(str(e.get('what')))
        return None if pop else farming({'what': e.get('what')}), e.get('got') or '', end_line(e['at'], why, done)
    if f and not f['running']:
        return None, '', end_line(f['at'], '')   # Bridge wasn't there to hear why
    return None


def odyssey_line(has, m, now):
    """'Odyssey: ...' for the card, or ''. has: the key item is there now; m: Game.moglophones()."""
    if not m:
        return '🎶 Odyssey: **have a Moglophone**' if has else ''
    _, at, exact = m
    if has:
        return '🎶 Odyssey: **have a Moglophone** · next one %s' % ('**ready**' if now >= at else '<t:%d:R>' % at)
    return '🎶 Odyssey: Moglophone %s' % ('**ready**' if now >= at else '%s<t:%d:R>' % ('' if exact else 'at the latest ', at))


def status_block(s, f, on, now, full=False):
    """(title, text) of what the character is up to: 'Status: Farming Glavoid Shells (currently 16)'."""
    a = s.get('aa') or {}
    if on and f and f['running'] and f['age'] < 90:
        return '🌾 Status: ' + farm_title(f), farm_text(f, full) + miasma_text(s)
    since = 'Started <t:%d:R>' % (a.get('since') or 0)
    if on and a.get('mode') == 'farm':
        t, out = '🌾 Status: Farming ' + farming(a), []
        if a.get('beads') is not None:
            t += ' ({:,} beads)'.format(a['beads'])
            out.append('🐉 **%d** dragon%s · **%s** beads/hr' % (a.get('dragons', 0), '' if a.get('dragons') == 1 else 's', short(a.get('per_hour'))))
        if a.get('what') == 'tomb':
            out += tomb_text(a)
        elif a.get('note'):
            out.append('💬 ' + first_up(a['note']))
        if farming(a) == 'Domain Invasion' and dragon_totals(s):
            out.append(dragon_totals(s))
        return t, '\n'.join(out + [since])
    end = farm_end(s, f, on, now)
    if on and a.get('mode') and s.get('idle', 0) < 300:
        w = a.get('what')
        return '⚔️ Status: ' + doing(a).replace('aa ', 'AA ') + (' ' + w if w and w.startswith('with ') else ''), (
            'Hunting %s\n' % w if w and not w.startswith('with ') else '') + since + (
                # a farm that stops by itself leaves AutoAttack defending you
                '\n' + end[2] if end and now - (s.get('farm_end') or {}).get('at', 0) < 10800 else '')
    if end and end[0]:   # another farm than the one in AutoAttack's farm file
        return '⏹️ Status: Not farming', '\n'.join(x for x in ('Last: ' + end[0], first_up(end[1]), end[2]) if x)
    if f and f['lines']:
        return '⏹️ Status: Not farming', 'Last: %s\n%s' % (farm_title(f).replace('Farming ', '').replace('(currently', '(had'), farm_text(dict(f, running=False), full) + ('\n' + end[2] if end else ''))
    return '⏹️ Status: Not farming', 'Nothing is running.'


JOBS = dict(WAR='Warrior', MNK='Monk', WHM='White Mage', BLM='Black Mage', RDM='Red Mage', THF='Thief', PLD='Paladin',
            DRK='Dark Knight', BST='Beastmaster', BRD='Bard', RNG='Ranger', SAM='Samurai', NIN='Ninja', DRG='Dragoon',
            SMN='Summoner', BLU='Blue Mage', COR='Corsair', PUP='Puppetmaster', DNC='Dancer', SCH='Scholar', GEO='Geomancer',
            RUN='Rune Fencer')


# the addons on the card: name, folder and file, repository and branch on GitHub (Bridge.lua: U.all)
ADDONS = (('Bridge', 'Bridge', 'bridge', 'main'), ('AutoAttack', 'autoattack', 'autoattack', 'main'),
          ('GearSwap', 'GearSwap', 'gearswap', 'main'), ('FindAll', 'findAll', 'findall', 'main'), ('GardenHelper', 'GardenHelper', 'gardenhelper', 'major'), ('MuleLogger', 'MuleLogger', 'mulelogger', 'main'))
ADDON_DIR = os.path.normpath(os.path.join(HERE, '..'))
NEWEST = {'at': 0}   # the versions on GitHub, by name, and the commits they were read from
INSTALLED = {}
MULES = {'here': False}   # Shadowhammer's PC: MuleLogger belongs on it (make_bot)


def tracked():
    return [a for a in ADDONS if a[0] != 'MuleLogger' or MULES['here']]


def look_newest():
    """Reads the versions out of the manifests on GitHub: those of the newest commit, because the
    file on a branch can be 5 minutes old there. The commit is asked for the way git does it, which
    has no hourly limit."""
    def get(url, size):
        r = urllib.request.Request(url, headers={'User-Agent': 'git/2.0 (Bridge bot)', 'Cache-Control': 'no-cache'})
        with urllib.request.urlopen(r, timeout=15) as f:
            return f.read(size).decode('utf-8', 'replace')
    for name, _, repo, branch in tracked():
        repo = 'thrydwolfvalefor/' + repo
        try:
            m = re.search(r'([0-9a-f]{40}) refs/heads/%s\s' % branch, get('https://github.com/%s/info/refs?service=git-upload-pack' % repo, 1000000))
            if not m or NEWEST.get(repo) == m.group(1):
                continue
            sha = m.group(1)
            m = re.search(r'^version=([\d.]+)', get('https://raw.githubusercontent.com/%s/%s/manifest.txt' % (repo, sha), 4000), re.M)
            if m:
                NEWEST[name], NEWEST[repo] = m.group(1), sha
        except (OSError, ValueError) as e:   # offline: keep the one known
            log.info('version of %s on GitHub: %s', repo, e)


def main_file(folder):
    return os.path.join(ADDON_DIR, folder, ('gearswap' if folder == 'GearSwap' else folder) + '.lua')


def check_addons(s):
    """v1.35.0: what the game itself says is running, against GitHub: [(ok, line)]."""
    out, run = [], s.get('addons') or {}
    for name, folder, _, _ in tracked():
        have, new = s.get('version') if name == 'Bridge' else run.get(name), NEWEST.get(name)
        if not have:
            out.append((False, '🔴 %s is not loaded in the game%s' % (name, '' if installed(name, folder) else ', and not installed')))
        elif new and ver_key(have) < ver_key(new):
            out.append((False, '🟡 %s v%s is running, v%s is on GitHub' % (name, have, new)))
        else:
            out.append((True, '🟢 %s v%s%s' % (name, have, '' if new else ' (GitHub could not be asked)')))
    return out


def missing():
    """The addons that aren't on this PC at all."""
    return [a for a in tracked() if a[0] != 'Bridge' and not os.path.isfile(main_file(a[1]))]


# the first version of each that can update itself (the same numbers are in Bridge.lua, U.all)
FROM = {'AutoAttack': '4.62', 'GearSwap': '1.0.14', 'FindAll': '2.0.0', 'GardenHelper': '2.32.0', 'MuleLogger': '2.65.0'}


def numbers(v):
    return tuple(int(x) for x in re.findall(r'\d+', v or ''))


def too_old():
    """The addons on this PC that can't update themselves yet."""
    return [a for a in tracked() if a[0] in FROM and os.path.isfile(main_file(a[1])) and numbers(installed(a[0], a[1])) < numbers(FROM[a[0]])]


def install(name, folder, repo, branch, replace=False):
    """Puts an addon into Windower's addons folder, from GitHub. Files that exist stay as they are; with replace
    (one too old to update itself) those its own updater would replace are replaced: what its manifest lists, but
    nothing in data/. They are copied to backups/ first, and put back when something goes wrong.
    Returns its version; raises OSError or ValueError with the reason when it doesn't work."""
    repo = 'thrydwolfvalefor/' + repo
    m = re.search(rb'([0-9a-f]{40}) refs/heads/%s\s' % branch.encode(), fetch('https://github.com/%s/info/refs?service=git-upload-pack' % repo, 1000000))
    if not m:
        raise ValueError('GitHub has no %s of it' % branch)
    sha, files = m.group(1).decode(), {}
    if name == 'AutoAttack':   # by its manifest: all but the 180 MB of walk meshes, which it gets zone by zone
        raw = 'https://raw.githubusercontent.com/%s/%s/' % (repo, sha)
        files['manifest.txt'] = fetch(raw + 'manifest.txt', 100000)
        for f, size in re.findall(r'^\w+=([\w./-]+) (\d+)', files['manifest.txt'].decode('utf-8', 'replace'), re.M):
            if not f.startswith('mesh/'):
                files[f] = fetch(raw + f, 20000000)
                if len(files[f]) != int(size):
                    raise ValueError('%s came incomplete' % f)
    else:
        with zipfile.ZipFile(io.BytesIO(fetch('https://codeload.github.com/%s/zip/%s' % (repo, sha), 60000000))) as z:
            for i in z.infolist():
                f = i.filename.partition('/')[2]   # without the folder GitHub puts around it
                if f and not i.is_dir() and not f.startswith('.git'):
                    files[f] = z.read(i)
    main = os.path.basename(main_file(folder))
    v = re.search(rb"^_addon\.version\s*=\s*['\"]([\d.]+)", files.get(main, b''), re.M)
    if not v:
        raise ValueError('%s is not in it' % main)
    for f in files:
        p = f.split('/')
        if '..' in p or '' in p or ':' in f or '\\' in f:
            raise ValueError('odd file name: %s' % f)
    own = set()   # what may be replaced
    if replace:
        for l in files.get('manifest.txt', b'').decode('utf-8', 'replace').splitlines():
            m = re.match(r'\w+=(.+?)\s*$', l)
            if m and not l.startswith('version='):   # "name size", GearSwap: "size sum name"
                x = re.match(r'\d+ [0-9a-f]{8} (.+)', m.group(1)) or re.match(r'(.+) \d+$', m.group(1))
                if x and not x.group(1).lower().startswith('data/'):
                    own.add(x.group(1))
        own = {f for f in own if f in files} | {'manifest.txt'} if main in own else set()
        if not own:
            raise ValueError('its file list could not be read')
    root = os.path.join(ADDON_DIR, folder)
    back = os.path.join(root, 'backups', 'v%s before Bridge %s' % (installed(name, folder) or 'x', time.strftime('%Y-%m-%d %H%M')))
    saved, new = [], []
    try:
        for f in sorted(files, key=lambda f: f == main):   # the addon's own file last: until then it counts as missing
            p = os.path.join(root, *f.split('/'))
            there = os.path.exists(p)
            if there:
                with open(p, 'rb') as g:
                    if f not in own or g.read() == files[f]:
                        continue
                b = os.path.join(back, *f.split('/'))
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(p, b)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p + '.new', 'wb') as g:
                g.write(files[f])
            os.replace(p + '.new', p)
            if there:
                saved.append((p, b))
            else:
                new.append(p)
    except OSError:
        if replace:
            for p, b in saved:
                shutil.copy2(b, p)
            for p in new:
                os.remove(p)
        raise
    return v.group(1).decode()


def fetch(url, limit):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Bridge'}), timeout=60) as r:
        b = r.read(limit + 1)
    if len(b) > limit:
        raise ValueError('more than expected')
    return b


def installed(name, folder):
    """The version of an addon's file on this PC (read again when it changed). None = not there."""
    p = os.path.join(ADDON_DIR, folder, ('gearswap' if folder == 'GearSwap' else folder) + '.lua')
    try:
        st = os.stat(p)
        if INSTALLED.get(name, (None,))[0] != (st.st_mtime, st.st_size):
            with open(p, 'rb') as f:
                m = re.search(rb"^_addon\.version\s*=\s*['\"]([\d.]+)", f.read(), re.M)
            INSTALLED[name] = (st.st_mtime, st.st_size), m.group(1).decode() if m else None
        return INSTALLED[name][1]
    except OSError:
        return None


def ver_key(v):
    k = [int(x) for x in re.findall(r'\d+', str(v))]
    while k and not k[-1]:
        k.pop()
    return k


def foot(s, on=True):
    """The PC, then a line each for the addons that are not loaded, outdated and up to date."""
    run = (s or {}).get('addons') if on else None   # what runs in the game; None = not known (yet)
    off, old, ok, wait = [], [], [], []
    for name, folder, _, _ in tracked():
        have, new = installed(name, folder), NEWEST.get(name)
        if name == 'Bridge' and on and s and s.get('version'):
            have = s['version']
        elif not have:
            off.append(name + ' (not installed)')
            continue
        elif run is not None:
            if name not in run:
                off.append(name)
                continue
            have = run[name] if ver_key(run[name]) else have
        if not have:
            continue
        (wait if not new else old if ver_key(have) < ver_key(new) else ok).append(name)
    mem = memory_text(MEMORY.get((s or {}).get('name'))) if on else ''
    each = addons_text(MEMORY.get('addons') or {}) if mem else ''
    return '\n'.join([PC + (' · ' + mem if mem else '')] + ([each] if each else []) + ['%s: %s' % (t, ', '.join(l)) for t, l in (
        ('🔴 Not loaded', off), ('🟡 Outdated', old), ('🟢 Updated', ok), ('⚪ Not checked yet', wait)) if l])


def job_line(s):
    """'ML50 Warrior / LV59 Thief', 'LV75 Red Mage / LV37 Black Mage'."""
    m = re.match(r'([A-Z]{3})(\d*)(?:/([A-Z]{3})(\d*))?', str(s.get('job') or ''))
    if not m:
        return ''
    ml = s.get('ml') if m.group(2) == '99' else None
    out = '%s %s' % ('ML%d' % ml if ml else 'LV' + m.group(2), JOBS.get(m.group(1), m.group(1)))
    if m.group(3) in JOBS and m.group(4) not in ('', '0'):
        out += ' / LV%s %s' % (m.group(4), JOBS[m.group(3)])
    return out


def location(s, cfg):
    return 'Mog House' if s.get('mog_house') else first_up(cfg['places'].get(str(s.get('zone')), place(s)))


def headline(s, f, on, now, cfg):
    """(what the character is up to in a few words, whether that says how: walking, fighting ...)."""
    a, act = s.get('aa') or {}, s.get('activity')
    if not on:
        return 'Offline', True
    if act == 'dead' or s.get('status') == 'dead':
        return 'Dead', True
    if f and f['running'] and f['age'] < 90:
        return 'Farming' + (' ' + many(f['item']) if f.get('item') else ' Domain Invasion' if f.get('di') else ''), False
    if a.get('mode') == 'farm':
        return 'Farming ' + farming(a), False
    if a.get('mode') and s.get('idle', 0) < 300:
        mates = [cfg['nicknames'].get(p.get('name'), p.get('name')) for p in s.get('party') or [] if not p.get('trust') and not p.get('away')]
        if a['mode'] == 'fight' and mates:
            return 'EP farming with ' + ', '.join(mates), False
        if a['mode'] == 'fight' or (s.get('rates') or {}).get('ep'):
            return 'Farming EP', False
        return 'Fighting', True
    return {'fighting': 'Fighting', 'walking': 'Wandering around', 'resting': 'Resting', 'riding': 'Riding',
            'talking': 'Chatting with the locals'}.get(act, 'Chillin'), True


# v1.44.0 (Mark, 01-02 09:06: "a lot of different words to use there ... something silly like poking the neighbors or
# watching the clouds", 09:07: "but to still get the meaning around ... farming ... as long as we understand there's
# still a farm going on"): what the card says for each headline(). {} = what is farmed / who is there.
WORDS = {
    'Chillin': """Chillin|Relaxing|Poking the neighbors|Watching the clouds|Counting Chocobos|Twiddling thumbs|Loafing about
        |Taking it easy|Doing absolutely nothing|Staring into space|Daydreaming|Napping standing up|Humming a tune
        |Whistling badly|Admiring the scenery|Admiring own boots|Pretending to be a statue|Holding up a wall
        |Waiting for something shiny|Kicking pebbles|Counting pebbles|Cloud watching, found a Mandragora|Soaking up the sun
        |Smelling the flowers|Practicing heroic poses|Flexing at nobody|Judging everyone's outfits|People watching
        |Thinking deep thoughts|Thinking about lunch|Snacking|Sipping tea|Polishing the armor|Sharpening things that are sharp
        |Untangling a fishing line|Looking for the any key|Wondering what this button does|Forgot what we came here for
        |Making shadow puppets|Talking to a rock|Losing a staring contest with a rock|Teaching a crab to dance
        |Annoying the Moogle|Avoiding chores|Procrastinating like a pro|Lollygagging|Vegging out|Idling with style
        |Being decorative|Blending in with the scenery|Catching some rays|Chasing butterflies, mentally|Stretching
        |Yawning|Perfecting the art of laziness|On a coffee break|On a break from the break|Writing bad poetry
        |Rehearsing a victory dance|Counting gil that isn't there|Plotting world domination|Waiting for the airship
        |Enjoying the breeze|Listening to the birds|Drawing in the dirt|Guarding this exact spot|Standing around heroically""",
    'Wandering around': """Wandering around|Out for a stroll|Stretching the legs|Going places|On the move|Taking the scenic route
        |Totally not lost|Walking in circles|Following own nose|Getting the steps in|Roaming about|Sightseeing
        |Off on an adventure|Running errands|Wearing out the boots|Exploring|Marching along|Looking for a shortcut
        |Ignoring the map|Trotting along""",
    'Chatting with the locals': """Chatting with the locals|Gossiping with the locals|Haggling with a shopkeeper|Bothering the locals
        |Nodding politely at a local|Swapping stories with the locals|Asking a local for directions|Talking someone's ear off
        |Listening to a very long story|Catching up on the local gossip|Telling tall tales to the locals|Making small talk
        |Charming the locals|Pretending to read the dialogue|Interviewing the townsfolk|Talking shop""",
    'Resting': """Resting|Catching some breath|Taking a knee|Licking some wounds|Having a breather|Recharging|Putting the feet up
        |Resting the eyes|Sitting this one out|Nursing some bruises|Taking five""",
    'Riding': """Riding|Saddled up|Galloping along|Riding into the sunset|Enjoying the ride|Giddy up!|Wind in the hair
        |In the saddle|Letting someone else do the walking|Trotting in style""",
    'Dead': """Dead|Dead, kissing the dirt|Dead, taking a dirt nap|Face down in the dirt|KO'd, counting stars|Dead, blaming the healer
        |Dead, blaming the lag|Dead, inspecting the floor|Dead, it was a trap|KO'd, send help|Dead as a doornail|Mostly dead
        |Dead, but still good looking|KO'd, tasting the floor|Dead, that looked easier on paper|Dead, waiting for a Raise
        |KO'd, zigged instead of zagged|Dead, regretting everything|Dead, hugging the ground|KO'd, the mob sends its regards""",
    'Fighting': """Fighting|Cracking skulls|Swinging at things|Settling a disagreement|Throwing down|Picking a fight|Kicking tail
        |Bonking monsters|In the thick of battle|Teaching a monster some manners|Trading blows|Making a monster's day worse
        |Brawling|Hitting it until it drops loot""",
    'Farming EP': """Farming EP|Grinding EP|Soaking up EP|Stacking up EP|Piling up EP|Hoarding EP|Turning monsters into EP
        |Chasing that EP|On an EP diet""",
    'EP farming with {}': """EP farming with {}|Grinding EP with {}|Soaking up EP with {}|Stacking up EP with {}|Splitting the EP with {}
        |Hoarding EP with {}|Turning monsters into EP with {}""",
    'Farming {}': """Farming {}|Out farming {}|Busy farming {}|Happily farming {}|Still farming {}|Hard at work farming {}
        |Farm duty: {}|Farming {}, no slacking|Farming {} like a champ|Farming {} until the cows come home
        |Farming {}, wish us luck|Farming {} with a smile""",
}
WORDS = {k: [' '.join(x.split()) for x in v.split('|')] for k, v in WORDS.items()}
WORDS_FOR = 600   # the same words for this long, then others


def fun_words(head, name, since, now):
    """Other words for a headline(): another set each time, and others again every 10 min; none comes back before all
    of them were there. The same for the same moment, so the card doesn't flicker."""
    key, what = head, ''
    if head not in WORDS:
        for t in ('EP farming with ', 'Farming '):
            if head.startswith(t):
                key, what = t + '{}', head[len(t):]
                break
        else:
            return head
    words = WORDS[key][:]
    random.Random('%s %d %s' % (name, since, key)).shuffle(words)
    return words[max(0, int(now - since)) // WORDS_FOR % len(words)].replace('{}', what)


def status_minutes(book, n, head, now):
    """v1.44.0 (Mark, 01-02 09:02: "put a number of minutes there that shows how long it's been that status"): since
    when the character `n` has been up to `head`, for the card's top lines: ' · 12 min'. Something else for less than
    a minute (a few steps, a word with a Moogle, a reload) does not start the count again. book is kept over restarts;
    after 10 min without the bot nobody knows what happened: it counts from now."""
    key = 'EP' if head.startswith(('EP farming', 'Farming EP')) else head   # whoever else is there
    b = book.get(n)
    if not b or now - b['seen'] > 600 or now < b['seen'] - 60:
        b = book[n] = {'key': key, 'since': now}
    elif b['key'] != key:
        old = b.get('was')   # [key, since, when it stopped]
        since = old[1] if old and old[0] == key and now - old[2] < 60 else now
        b.update(was=[b['key'], b['since'], now], key=key, since=since)
    b['seen'] = now
    m = int(now - b['since']) // 60
    return ' · ' + ('just now' if m < 1 else '%d min' % m if m < 60 else '%d h %d min' % (m // 60, m % 60))


def answer(lines, n=12, size=1700):
    """The game's answer: the start of it, without the date and the addon / character names."""
    out = [re.sub(r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\s*', '', l) for l in lines]
    out = [re.sub(r'^(\[AA\]\s*)(?:[A-Z][a-z]+: )?', '', l).replace('`', "'").strip() for l in out]
    out = [l for l in out if l]
    keep, left = [], size
    for l in out[:n]:
        if len(l) > left:
            break
        keep.append(l)
        left -= len(l) + 1
    if not keep and out:
        keep = [out[0][:size]]
    more = len(out) - len(keep)
    return '\n'.join(keep), more


def farm_command(cmd):
    """'aa farm X' typed in Discord -> X, when X is a farm and not status / stop."""
    m = re.match(r'aa farm (.+)$', cmd.strip(), re.I)
    if m and m.group(1).split()[0].lower() not in ('status', 'st', 'stop', 'spot'):
        return m.group(1).strip()


def short(n):
    n = int(n or 0)
    return '%.1fM' % (n / 1e6) if n >= 999950 else '%.1fk' % (n / 1e3) if n >= 1000 else str(n)


def pace(s):
    """EP an hour and DPS, as measured by Bridge."""
    r, d, out = s.get('rates') or {}, s.get('dps') or {}, []
    k = next((k for k in ('ep', 'cp', 'xp') if r.get(k)), None)
    if k:
        out.append('📈 **%s** %s/hr' % (short(r[k]), k.upper()))
    if d.get('party'):
        out.append('💥 **%s** DPS' % short(d['party']) + (' (%s %s)' % (s.get('name'), short(d['me'])) if d.get('me') and d['me'] != d['party'] else ''))
    return ' · '.join(out)


def read_card(embeds):
    """A card as posted on Discord, by whichever PC -> what it says, or None when it isn't one."""
    text = '\n'.join(e.description or '' for e in embeds)
    up = re.search(r'Updated <t:(\d+):R>', text)
    top = []
    for l in (embeds[0].description or '').split('\n') if embeds else ():
        m = re.fullmatch(r'\*\*(.+)\*\*', l)
        if not m:
            break
        top.append(m.group(1))
    if not up or len(top) < 3:
        return None
    foot_ = next((e.footer.text for e in reversed(embeds) if e.footer and e.footer.text), '')
    c = {'name': top[0], 'job': top[1] if len(top) > 3 else '', 'place': top[-2], 'doing': top[-1], 'updated': int(up.group(1)), 'pc': foot_.split('\n')[0].split(' · ')[0], 'more': [],
         'addons': [l for l in foot_.split('\n')[1:] if l.startswith(('🔴', '🟡'))]}
    for l in text.split('\n')[len(top):]:
        if l.strip('\u200b ') and not l.startswith(('Updated', '❤️', '🔕', '🔷', '**')):
            c['more'].append(l)
    for e in embeds:
        for f in e.fields:
            if f.name and f.name != '\u200b':   # the farm: how many so far, how far the loop is, the step
                have = re.search(r'\((?:currently )?([^()]+)\)$', f.name)
                rows = [re.sub(r'^[🟩⬛ ]+', '', r) for r in f.value.split('\n')]
                c['more'] += (['🎒 **%s** so far' % have.group(1)] if have else []) + [r for r in rows[:2] if r and not r.startswith(('⏳', '🏁', 'Started'))]
    return c


def short_text(x, n):
    return x if len(x) <= n else x[:n - 1].rstrip() + '…'


# key: (name, silt a tier, what unlocks it: kills in the book, the counts for tiers 1 to 11). BG Wiki, Vorseals;
# checked against Shadowhammer's own tiers, 12-31.
DRAGON_TIERS = (1, 5, 10, 20, 40, 60, 80, 100, 160, 240, 360)
VORSEALS = {
    'hp': ('HP / MP', 1200, 'kills', (10, 50, 100, 500, 1000, 5000, 10000, 25000, 50000, 75000, 110000)),
    'spoils': ('Spoils', 50000, 'nms', (10, 25, 50, 100, 200, 350, 550, 800, 1100, 1500, 2000)),
    'regen': ('Regen', 1500, 'azi', DRAGON_TIERS), 'refresh': ('Refresh', 1500, 'naga', DRAGON_TIERS), 'acc2': ('Accuracy++', 1500, 'quetz', DRAGON_TIERS),
    'acc': ('Accuracy / Evasion', 600, None, ()), 'def': ('Defense', 600, None, ()), 'atk': ('Attack', 600, None, ()),
    'macc': ('Magic Accuracy / Evasion', 600, None, ()), 'mdef': ('Magic Defense', 600, None, ()), 'matk': ('Magic Attack', 600, None, ()),
    'dex': ('DEX / AGI', 800, None, ()), 'str': ('STR / VIT', 800, None, ()), 'int': ('INT / MND / CHR', 800, None, ()),
    'rare': ('Rare Enemy', 1000, None, ()), 'luck': ('Luck', 1000, None, ()), 'killer': ('Killer', 10000, None, ()),
    'null': ('Nullify damage', 10000, None, ()), 'dt': ('Damage taken', 10000, None, ()), 'beads2': ('Escha Beads+', None, None, ()),
}
VR_MAX = {k: 3 if k in ('killer', 'null', 'dt') else 11 for k in VORSEALS}   # 196 in all
VR_BITS = ('hp', 'spoils', 'regen', 'refresh', 'beads2', 'acc2')   # these can be told apart in what the game sends; of the others only the sum
CAPS = {'silt': 1000000000, 'beads': 50000, 'kills': 110000, 'nms': 2000, 'azi': 360, 'naga': 360, 'quetz': 360}
SHORT_VR = {'null': 'Nullify dmg', 'dt': 'Damage taken', 'acc': 'Acc / Evasion', 'macc': 'M.Acc / M.Eva', 'int': 'INT/MND/CHR', 'mdef': 'Magic Def', 'matk': 'Magic Atk'}
COUNTS = {'kills': 'monsters', 'nms': 'NMs', 'azi': 'Azi Dahaka', 'naga': 'Naga Raja', 'quetz': 'Quetzalcoatl'}


def vorseal_up(v):
    """(key -> tiers unlocked, how many more wait somewhere among the others; None = not known)."""
    if not v or not v.get('tiers'):
        return {}, None
    t, got = v['tiers'], v.get('up') or {}
    up = {k: got[k] for k in VR_BITS if got.get(k) is not None}
    if v.get('at_book'):   # by the kills; the newer of the two is the higher one
        for k, (_, _, c, at) in VORSEALS.items():
            if c:
                up[k] = max(up.get(k, 0), sum((v.get(c) or 0) >= x for x in at))
    if got.get('rest') is None:
        return up, None
    others = [k for k in VORSEALS if k not in VR_BITS]
    more = max(0, got['rest'] - sum(t.get(k, 0) for k in others))
    if not more:   # as many unlocked as bought: none waits, so each is what you have
        up.update({k: t.get(k, 0) for k in others})
    return up, more


def vorseal_todo(v):
    """[(key, tier you have, tiers unlocked)] that can be bought."""
    if not v or not v.get('tiers'):
        return []
    return [(k, v['tiers'].get(k, 0), n) for k, n in vorseal_up(v)[0].items() if n > v['tiers'].get(k, 0)]


def with_dragons(v, dragons):
    """A dragon killed since the book was read counts already."""
    seen = {d.get('name'): (d.get('total') or 0) + (d.get('since') or 0) for d in dragons or () if isinstance(d, dict)}
    return dict(v, **{k: max(v.get(k) or 0, seen.get(COUNTS[k], 0)) for k in ('azi', 'naga', 'quetz')})


def vorseal_line(v, dragons=()):
    """Two short lines for the card: the vorseals, and what was defeated in the Escha zones."""
    if not v:
        return ''
    n, l = with_dragons(v, dragons), []
    if v.get('tiers'):
        ready = sum(up - have for _, have, up in vorseal_todo(n)) + (vorseal_up(n)[1] or 0)
        l.append('🌀 Vorseals: %d/%d (%s) · silt %s/1B%s' % (sum(v['tiers'].values()), sum(VR_MAX.values()), '**%d ready**' % ready if ready else 'none ready',
                                                       short(v.get('silt') or 0), ' · beads %s' % ('**50k (full)**' if v['beads'] >= CAPS['beads'] else short(v['beads']) + '/50k') if v.get('beads') is not None else ''))
    if v.get('at_book'):
        l.append('⚔️ Escha: %s mobs · %s NMs · 🐉 Azi %d · Naga %d · Quetz %d' % (format(v.get('kills') or 0, ','), format(v.get('nms') or 0, ','), n['azi'], n['naga'], n['quetz']))
    return '\n'.join(l)


# v1.29.0 (Mark, 12-31 03:21: "how could I shared the current DI location, or at least the last DI and
# when it was killed?"; 03:28: "what about having the BOT post the kill time of the dragon in
# aa-learnings?"): posted in #aa-learnings by whichever PC hears it first; every PC's bot reads the
# newest one there for its own card. v1.32.0 (10:27: "post there anytime it sees notices in the Unity
# chat"): a post for each notice; before, one message a dragon was edited, so only kills were left.
DRAGONS = {'Azi Dahaka': "Escha Zi'Tah", 'Naga Raja': "Escha Ru'Aun", 'Quetzalcoatl': 'Reisenjima'}   # in their order
DI_SAYS = {'warn': 'could appear soon', 'adds': 'its monsters are up', 'boss': 'is up', 'dead': 'killed'}
DI_RANK = list(DI_SAYS)


def di_where(d):
    return DRAGONS[d['boss']] + (' (%s)' % d['spot'] if d.get('spot') else '')


def di_post(d):
    return '🐲 **%s** %s <t:%d:t> · %s · %s' % (d['boss'], DI_SAYS[d['stage']], d['at'], di_where(d), d['world'])


def di_read(text):
    m = re.fullmatch(r'🐲 \*\*(.+?)\*\* (.+?) <t:(\d+):t> · .+?(?: \(([A-Z]-\d+)\))? · (\w+)', text or '')
    stage = m and next((k for k, v in DI_SAYS.items() if v == m.group(2)), None)
    if not stage or m.group(1) not in DRAGONS:
        return None
    return {'boss': m.group(1), 'stage': stage, 'at': int(m.group(3)), 'spot': m.group(4), 'world': m.group(5)}


def di_new(d, old):
    """Is d news after old?"""
    if not old or d['boss'] != old['boss']:
        return not old or d['at'] > old['at']
    if abs(d['at'] - old['at']) < 1800 and old['stage'] != 'dead':   # the same dragon, further on
        return DI_RANK.index(d['stage']) > DI_RANK.index(old['stage'])
    return d['at'] - old['at'] > 300


# minutes until the next dragon is up, from what was last heard: 1,800 dragons in Mark's December logs.
# After a kill 14.4 (half of them 13 to 16), after "could appear" 12.1, after its monsters 2.1.
DI_WAIT = {'dead': 14.4, 'warn': 12.1, 'adds': 2.1}


def di_when(d, now):
    at = int(d['at'] + DI_WAIT[d['stage']] * 60)
    return 'due now' if now > at else 'up about <t:%d:R>' % at


def di_next(d, now):
    """While the farm runs: only when the next one is up."""
    if not d or d['stage'] == 'boss' or now - d['at'] > 1400:
        return ''
    l = list(DRAGONS)
    return '⏳ %s %s' % (l[(l.index(d['boss']) + (d['stage'] == 'dead')) % 3], di_when(d, now))


def di_line(d, now):
    if not d or now - d['at'] > (10800 if d['stage'] == 'dead' else 1800):
        return ''
    if d['stage'] != 'dead':
        return '🐲 DI: **%s** %s in %s (%s)' % (d['boss'], DI_SAYS[d['stage']], di_where(d), di_when(d, now) if d['stage'] != 'boss' else '<t:%d:R>' % d['at'])
    t = '🐲 DI: %s killed <t:%d:R>' % (d['boss'], d['at'])
    if now - d['at'] < 1400:   # they take turns, 10 to 23 minutes apart
        l = list(DRAGONS)
        n = l[(l.index(d['boss']) + 1) % 3]
        t += '\n⏳ Next: **%s** in %s, %s' % (n, DRAGONS[n], di_when(d, now))
    return t


def domain_line(d, now):
    if not d or d.get('held') is None:
        return ''
    today, most = d.get('today') or 0, d.get('max') or 100
    if d.get('reset') and now >= d['reset']:   # the character went offline before the reset
        today = 0
    return '🎖️ Domain Points: %s (today: %d/%d)' % (format(d['held'], ','), today, most)   # no dot between: "980 · 0" reads as one number


def vorseal_text(v, dragons=()):
    if not v:
        return ('Nothing read yet, kupo. Stand still for a few seconds next to Affi (Escha - Zi\'Tah), Dremi (Escha - Ru\'Aun) or Shiftrix (Reisenjima): '
                'Bridge reads them and the Register of Deeds by itself, without a menu.')
    v = with_dragons(v, dragons)
    l, silt, todo = [], v.get('silt') or 0, vorseal_todo(v)
    up, more = vorseal_up(v)

    def of(k):
        return '**%s**/%s' % (format(v.get(k) or 0, ','), format(CAPS[k], ','))
    if v.get('at_npc'):
        l.append('💰 Silt %s%s' % (of('silt'), ' · Escha Beads %s' % of('beads') if v.get('beads') is not None else ''))
    if v.get('at_book'):
        l.append('⚔️ Monsters %s · NMs %s' % (of('kills'), of('nms')))
        l.append('🐉 Azi Dahaka %s · Naga Raja %s · Quetzalcoatl %s · Mireu **%d**' % (of('azi'), of('naga'), of('quetz'), v.get('mireu') or 0))
    if v.get('tiers'):
        cost = sum((n - have) * (VORSEALS[k][1] or 0) for k, have, n in todo)
        l += ['', '**Ready to buy**' + (' (%s silt%s)' % (format(cost, ','), '' if silt >= cost else ', more than you have') if cost else '')]
        l += ['✅ **%s** tier %s%s' % (VORSEALS[k][0], n if n - have == 1 else '%d to %d' % (have + 1, n), ' · %s silt' % format((n - have) * VORSEALS[k][1], ',') if VORSEALS[k][1] else '') for k, have, n in todo]
        if more:
            l.append('✅ **%d more** from missions, quests, titles or NMs: his list shows which' % more)
        if not todo and not more:
            l.append('Nothing right now: you have bought everything you unlocked.' if more is not None else 'Nothing by kills. The others are read at the next visit.')
    if v.get('at_book') and v.get('tiers'):
        l += ['', '**Next unlocks** (one square = one tier)']
        for k, (name, _, c, at) in VORSEALS.items():
            if c:
                i, n = up[k], v.get(c) or 0
                l.append('🟩' * i + ('🟨' + '⬛' * (len(at) - i - 1) if i < len(at) else ''))
                l.append('**%s** \u2003 %d of %d%s' % (name, i, len(at), ' \u2003 next in **%s** %s' % (format(max(0, at[i] - n), ','), COUNTS[c] + (' kills' if c in ('azi', 'naga', 'quetz') else '')) if i < len(at) else ' \u2003 all done'))
    if v.get('tiers'):
        t = v['tiers']
        l += ['', '**All vorseals: %d of %d**' % (sum(t.values()), sum(VR_MAX.values())), '```', '%-13s%4s%9s%4s%7s' % ('', 'Have', 'Unlocked', 'Max', 'Silt')]
        l += ['%-13s%4d%9s%4d%7s' % (SHORT_VR.get(k, name), t.get(k, 0), up.get(k, '?'), VR_MAX[k], format(silt1, ',') if silt1 else '-') for k, (name, silt1, *_) in VORSEALS.items()]
        l.append('```')
        if more:
            l.append('-# ? = the %d waiting are among these.' % more)
        elif more is None:
            l.append('-# ? = read at the next visit to Affi, Dremi or Shiftrix.')
    at = [v[k] for k in ('at_npc', 'at_book') if v.get(k)]
    l.append('-# Read <t:%d:R>.' % min(at))
    return '\n'.join(l).strip()


def newest_cards(cards):
    best = {}
    for c in cards:
        if c['name'] not in best or c['updated'] > best[c['name']]['updated']:
            best[c['name']] = c
    return best


def is_on(c, now):
    return c['doing'] != 'Offline' and now - c['updated'] < 120


def friends_text(cards, now):
    """Who is on, where and what they do; then the others, the latest first."""
    best = newest_cards(cards)
    on, off = [], []
    for c in sorted(best.values(), key=lambda c: (-c['updated'] // 86400, c['name'])):
        if is_on(c, now):
            l = '🟢 **%s**%s\n📍 %s · %s' % (c['name'], ' · ' + c['job'] if c['job'] else '', c['place'], c['doing'])
            on.append(l + ('\n' + short_text(' · '.join(c['more']), 250) if c['more'] else '') + ''.join('\n' + short_text(l, 120) for l in c.get('addons') or ()))
        else:
            off.append((-c['updated'], '⚫ **%s** · %s <t:%d:R> · %s' % (c['name'], 'offline, last seen' if c['doing'] == 'Offline' else 'no word, last seen', c['updated'], c['place'])))
    return short_text('\n\n'.join(on + (['\n'.join(t for _, t in sorted(off))] if off else [])) or 'No cards found, kupo.', 4000), len(on)


def dragon_totals(s):
    """The Domain Invasion totals as an NPC gave them, and the kills since that talk."""
    l = s.get('dragons') or []
    if l:
        more = any(d.get('since') for d in l)
        return '🏆 ' + ' · '.join('%s **{:,}**%s'.format(d['total']) % (d['name'], ' +%d' % d['since'] if d.get('since') else '') for d in l) + (
            '\n(+ = since you last asked the NPC)' if more else '')


class Ledger:
    """What each character did, by the hour, for the morning summary."""

    def __init__(self, state):
        self.hours, self.last = state.setdefault('hours', {}), state.setdefault('last', {})
        self.samples = state.setdefault('samples', {})
        self.dirty = False

    def night(self, n, now, hours=12):
        r = [x for x in self.samples.get(n, []) if now - x[0] <= hours * 3600]
        return r if len(r) >= 3 and any(x[1] or x[2] for x in r) else None

    def add(self, n, now, key, v):
        if v > 0:
            h = self.hours.setdefault(n, {}).setdefault(str(int(now // 3600)), {})
            h[key] = h.get(key, 0) + v
            self.dirty = True

    def see(self, n, s, f, now):
        last, a, t = self.last.setdefault(n, {}), s.get('aa') or {}, s.get('totals') or {}
        old = last.get('totals')
        if t and t != old:
            same = old and old.get('sid') == t.get('sid')
            if old:   # the very first look only sets the start
                for k in ('kills', 'ep', 'cp', 'deaths'):
                    self.add(n, now, k, (t.get(k) or 0) - (old.get(k) or 0 if same else 0))
            last['totals'], self.dirty = t, True
        if f and f.get('item') and 'have' in f:
            if last.get('item') == f['item'] and f['have'] > last.get('have', 0):
                self.add(n, now, 'item:' + f['item'], f['have'] - last['have'])
            if (last.get('item'), last.get('have')) != (f['item'], f['have']):
                last.update(item=f['item'], have=f['have'])
                self.dirty = True
        smp = self.samples.setdefault(n, [])
        if not smp or now - smp[-1][0] >= 600:
            smp.append([int(now), (s.get('rates') or {}).get('ep') or 0, (s.get('dps') or {}).get('party') or 0])
            while now - smp[0][0] > 86400:
                smp.pop(0)
            self.dirty = True
        if a.get('beads'):
            b = [a.get('since'), a['beads'], a.get('dragons') or 0]
            o = last.get('beads') or [None, 0, 0]
            if b != o:
                same = o[0] == b[0]
                self.add(n, now, 'item:Escha Bead', b[1] - (o[1] if same else 0))
                self.add(n, now, 'dragons', b[2] - (o[2] if same else 0))
                last['beads'], self.dirty = b, True

    def summary(self, names, now, hours=12):
        since, out = int(now // 3600) - hours, []
        for n in names:
            t = Counter()
            for h, d in list(self.hours.get(n, {}).items()):
                if int(h) < int(now // 3600) - 72:
                    del self.hours[n][h]
                elif int(h) >= since:
                    t.update(d)
            row = ['⚔️ **{:,}** kills'.format(t['kills'])] if t['kills'] else []
            row += ['📈 **%s** %s' % (short(t[k]), k.upper()) for k in ('ep', 'cp') if t[k]]
            if t['dragons']:
                row.append('🐉 **%d** dragon%s' % (t['dragons'], '' if t['dragons'] == 1 else 's'))
            row += ['✨ {} x **{:,}**'.format(k[5:], v) for k, v in t.most_common() if k.startswith('item:')]
            if row:
                row.append('💀 **%d** death%s' % (t['deaths'], '' if t['deaths'] == 1 else 's') if t['deaths'] else '🛡️ no deaths')
                out.append('**%s**\n%s' % (n, '\n'.join(row)))
        if out:
            return '☀️ **Good morning, kupo!** While you slept (the last %d hours):\n\n%s' % (hours, '\n\n'.join(out))


def abyssea(s, now):
    """Seconds of Visitant status left, or None."""
    t = s.get('visitant_end')
    return max(0, t - now) if t else None


def party_list(s):
    """The party as the game lists it: the character first. Bridge sends only the others."""
    me = {'name': s.get('name'), 'hpp': s.get('hpp'), 'mpp': s.get('mpp') if s.get('max_mp') else None, 'tp': s.get('tp')}
    return [me] + (s.get('party') or [])[:5]


def bags_party(s, cfg):
    """Items on the left, the party on the right, as a block of 31 letters a line: the phone puts
    fields under each other, but leaves this side by side."""
    def yes(n):   # Rare: one or none
        return None if n is None else 'Yes' if n else 'No'
    left = [('Inv', s.get('inventory')), ('Prism', s.get('prism_powder')), ('Oil', s.get('silent_oil')),
            ('Curry', s.get('red_curry')), ('RR III', yes(s.get('reraise3'))), ('Warp', yes(s.get('instant_warp')))]
    ring = s.get('emp_ring')   # None: doesn't have one; -1: has it, but the charges can't be read
    left.append(('Emp Ring', 'No' if ring is None else '%d/3' % ring if ring >= 0 else '?'))
    if cfg['show_gil']:
        left.append(('Gil', '{:,}'.format(int(s.get('gil') or 0))))
    left = ['%-8s %s' % (k, '-' if v is None else v) for k, v in left]   # 8: Emp Ring
    right = []
    for p in party_list(s):
        n = str(p.get('name'))
        right.append('%-10s %4s' % (cfg['nicknames'].get(n, n)[:10], 'away' if p.get('away') else 'dead' if not p.get('hpp') else '%s%%' % p['hpp']))
    left, right = ['ITEMS'] + left, ['PARTY'] + right   # in the block, so that they line up
    rows = max(len(left), len(right))
    left, right = left + [''] * (rows - len(left)), right + [''] * (rows - len(right))
    return '```\n%s\n```' % '\n'.join(('%-14s  %s' % x).rstrip() for x in zip(left, right)).replace('`', "'")


def doing(a):
    return {'fight': 'aa fight', 'pull': 'aa pull', 'assist': 'aa assist', 'farm': 'aa farm'}.get(a.get('mode'), 'AutoAttack')


# --- pictures (Pillow) ---------------------------------------------------------
GRID = ('main', 'sub', 'range', 'ammo', 'head', 'neck', 'left_ear', 'right_ear',
        'body', 'hands', 'left_ring', 'right_ring', 'back', 'waist', 'legs', 'feet')
# where the item icons are in the game's files: first id, last id, file, id offset (as EquipViewer)
ICON_DATS = ((0x0001, 0x0FFF, '118/106', -1), (0x1000, 0x1FFF, '118/107', 0), (0x2000, 0x21FF, '118/110', 0),
             (0x2200, 0x27FF, '301/115', 0), (0x2800, 0x3FFF, '118/109', 0), (0x4000, 0x59FF, '118/108', 0),
             (0x5A00, 0x6FFF, '286/73', 0), (0x7000, 0x73FF, '217/21', 0), (0x7400, 0x77FF, '288/80', 0))


def icon(ffxi, item):
    """An item's 32x32 icon out of the game's files, or None."""
    from PIL import Image
    for lo, hi, dat, off in ICON_DATS:
        if lo <= item <= hi:
            try:
                with open(os.path.join(ffxi, 'ROM', *(dat + '.DAT').split('/')), 'rb') as f:
                    f.seek((item - lo - off) * 0x1400 + 0x2BD)
                    d = f.read(0x800)
            except OSError:
                return None
            if len(d) < 0x800:
                return None
            rot = [(b % 32) * 8 + b // 32 for b in range(256)]   # the bytes are stored rotated
            px = bytearray()
            for b in d[0x400:]:
                c = rot[b] * 4
                px += bytes((rot[d[c + 2]], rot[d[c + 1]], rot[d[c]], min(255, rot[d[c + 3]] * 2)))
            return Image.frombytes('RGBA', (32, 32), bytes(px)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def png(im, kind='PNG'):
    b = io.BytesIO()
    im.save(b, kind, **({'quality': 88} if kind == 'JPEG' else {}))
    b.seek(0)
    return b


def gear_grid(ffxi, gear):
    """The equipment window: 4 x 4 slots."""
    from PIL import Image, ImageDraw
    s, g = 72, 6
    im = Image.new('RGB', (4 * s + 5 * g, 4 * s + 5 * g), '#1b2140')
    d = ImageDraw.Draw(im)
    for i, slot in enumerate(GRID):
        x, y = g + (i % 4) * (s + g), g + (i // 4) * (s + g)
        d.rounded_rectangle((x, y, x + s, y + s), 6, fill='#2b3358', outline='#5a679c', width=2)
        ic = icon(ffxi, gear.get(slot) or 0) if ffxi and gear.get(slot) else None
        if ic:
            ic = ic.resize((64, 64), Image.Resampling.NEAREST)
            im.paste(ic, (x + 4, y + 4), ic)
    return im


def ffxi_windows():
    """Every game window: [(handle, title, process id, path of the program)]. Windows only."""
    import ctypes
    from ctypes import wintypes as w
    u = ctypes.WinDLL('user32', use_last_error=True)
    found = []
    proc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]

    def program(h):   # the one a window belongs to
        pid = w.DWORD()
        u.GetWindowThreadProcessId(w.HWND(h), ctypes.byref(pid))
        p = k.OpenProcess(0x1000, False, pid.value)
        if not p:
            return pid.value, ''
        b, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        k.QueryFullProcessImageNameW(w.HANDLE(p), 0, b, ctypes.byref(n))
        k.CloseHandle(w.HANDLE(p))
        return pid.value, b.value.replace('/', '\\')

    @proc
    def each(h, _):
        b = ctypes.create_unicode_buffer(256)
        u.GetClassNameW(w.HWND(h), b, 256)
        if u.IsWindowVisible(w.HWND(h)):
            pid, path = program(h)
            if b.value.lower() == 'ffxiclass' or path.split('\\')[-1].lower() == 'pol.exe':
                u.GetWindowTextW(w.HWND(h), b, 256)
                found.append((h, b.value, pid, path))
        return True
    u.EnumWindows(each, 0)
    return found


def his_window(found, name):
    """The character's own among them; a single one is his, too."""
    return next((x for x in found if x[1].strip().lower() == name.lower()), found[0] if len(found) == 1 else None)


def ffxi_window(name):
    """The game window of a character: (handle, None), or (None, why). Windows only."""
    if sys.platform != 'win32':
        return None, 'this is not Windows'
    import ctypes
    from ctypes import wintypes as w
    u = ctypes.WinDLL('user32', use_last_error=True)
    found = ffxi_windows()
    mine = [x[0] for x in [his_window(found, name)] if x]
    if not mine:
        return None, "I can't find %s's game window (windows: %s)" % (name, ', '.join(x[1] for x in found) or 'none')
    if u.IsIconic(w.HWND(mine[0])):
        return None, 'the game is minimized'
    return mine[0], None


# v1.36.0 (Mark, 12-31 20:06: "how much memory the game is taking and how much extra memory is left until
# possible issues"). The game is a 32-bit program: it runs out at 2 GB of addresses, or at 4 GB when its
# pol.exe is marked for that, however much the PC has. It crashed from about 250 MB before the end on.
MEMORY = {}   # character: (MB used, MB it can have or None)
MEM_EDGE = 250


def can_have(path):
    """2048 or 4096 (MB), from the program file; None = can't tell."""
    try:
        with open(path, 'rb') as f:
            b = f.read(4096)
        pe = int.from_bytes(b[60:64], 'little')
        return (4096 if b[pe + 22] & 0x20 else 2048) if b[pe:pe + 4] == b'PE\0\0' else None
    except (OSError, IndexError):
        return None


def addresses_used(pid):
    """MB of addresses a program uses, as Windows counts them (the number AutoAttack's POL-MEM has)."""
    import ctypes
    from ctypes import wintypes as w
    k, n = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('ntdll')
    k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    n.NtQueryInformationProcess.restype = ctypes.c_long
    n.NtQueryInformationProcess.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.ULONG, ctypes.c_void_p]
    p = k.OpenProcess(0x1000, False, pid)
    if not p:
        return None
    try:
        v = (ctypes.c_size_t * 11)()   # VM_COUNTERS: the most addresses ever, the addresses now, ...
        return v[1] / 1048576 if n.NtQueryInformationProcess(p, 3, v, ctypes.sizeof(v), None) == 0 and v[1] else None
    finally:
        k.CloseHandle(p)


def aa_memory():
    """What AutoAttack wrote down in the last 40 minutes, when Windows doesn't tell us."""
    p = os.path.join(ADDON_DIR, 'autoattack', 'data', 'aa_pol_memory.txt')
    try:
        if time.time() - os.path.getmtime(p) > 2400:
            return None
        with open(p, encoding='utf-8', errors='replace') as f:
            t = f.read()
    except OSError:
        return None
    m, laa = re.search(r'^\d+ \d+ \d+ (\d+) self\s*$', t, re.M), re.search(r'^laa ([01])', t, re.M)
    return m and (int(m.group(1)) / 1048576, {'1': 4096, '0': 2048}[laa.group(1)] if laa else None)


def game_memory(name):
    try:
        x = his_window(ffxi_windows(), name) if sys.platform == 'win32' else None
        used = addresses_used(x[2]) if x else None
        if used:
            return used, can_have(x[3]) or (4096 if used > 2048 else None)
    except Exception as e:   # only a number on the card: it must never stop the card
        if not MEMORY.get('failed'):
            log.warning('Game memory: %s: %s', type(e).__name__, e)
        MEMORY['failed'] = True
    return aa_memory()


def addon_memory(now):
    """The newest 'lua memory' list in Windower's console.log: {addon: MB}; {} when older than 45 minutes."""
    p = os.path.join(ADDON_DIR, '..', 'console.log')
    try:
        if now - os.path.getmtime(p) > 2700:
            return {}
        with open(p, 'rb') as f:
            f.seek(max(0, os.path.getsize(p) - 300000))
            t = f.read().decode('utf-8', 'replace')
    except OSError:
        return {}
    i = t.rfind('Addon memory usage:')
    m = re.search(r'(\d\d):(\d\d):\d\d [^\n]*$', t[:i]) if i >= 0 else None
    at = time.localtime(now)
    if not m or (at.tm_hour * 60 + at.tm_min - int(m.group(1)) * 60 - int(m.group(2))) % 1440 > 45:
        return {}
    out = {}
    for l in t[i:].splitlines()[1:]:
        m = re.search(r'>\s+(.+?)\s+Memory:\s*([\d.]+) (KB|MB|GB|B)\b', l)
        if m:
            out[m.group(1)] = float(m.group(2)) * {'B': 1e-6, 'KB': 1 / 1024, 'MB': 1, 'GB': 1024}[m.group(3)]
        elif out:
            break
    return out


def addons_text(l):
    """The biggest by name, the small ones together: one line."""
    big = sorted(((v, k) for k, v in l.items() if v >= 1), reverse=True)[:7]
    rest = len(l) - len(big)
    return l and '🧩 Addons %d MB: ' % round(sum(l.values())) + ' · '.join(
        ['%s %d' % ('FindAll' if k == 'findAll' else k, round(v)) for v, k in big] + (['%d small %d' % (rest, round(sum(l.values()) - sum(v for v, _ in big)))] if rest else [])) or ''


def memory_text(m):
    if not m:
        return ''
    used, most = m
    if not most:
        return '🧠 Game memory: %.1f GB' % (used / 1024)
    left = most - MEM_EDGE - used
    t = '%.1f GB' % (left / 1024) if left >= 1024 else '%d MB' % (left // 10 * 10)
    return '%s Game memory: %.1f of %d GB, ' % ('🟢' if left >= 500 else '🟡' if left >= 50 else '🔴', used / 1024, most // 1024) + (
        t + ' left until possible issues' if left >= 50 else 'restart the game soon')


def grab(name):
    """A picture of the character's game window, also when other windows are in front of it.
    (picture, None) or (None, why)."""
    h, why = ffxi_window(name)
    if not h:
        return None, why
    import ctypes
    from ctypes import wintypes as w
    from PIL import Image, ImageGrab
    u, g = ctypes.WinDLL('user32', use_last_error=True), ctypes.WinDLL('gdi32', use_last_error=True)
    for lib, fn, res, args in (
            (u, 'GetWindowDC', w.HDC, [w.HWND]), (u, 'ReleaseDC', ctypes.c_int, [w.HWND, w.HDC]),
            (u, 'PrintWindow', w.BOOL, [w.HWND, w.HDC, w.UINT]), (u, 'GetWindowRect', w.BOOL, [w.HWND, ctypes.POINTER(w.RECT)]),
            (u, 'GetClientRect', w.BOOL, [w.HWND, ctypes.POINTER(w.RECT)]), (u, 'ClientToScreen', w.BOOL, [w.HWND, ctypes.POINTER(w.POINT)]),
            (u, 'WindowFromPoint', w.HWND, [w.POINT]),
            (g, 'CreateCompatibleDC', w.HDC, [w.HDC]), (g, 'CreateCompatibleBitmap', w.HBITMAP, [w.HDC, ctypes.c_int, ctypes.c_int]),
            (g, 'SelectObject', w.HGDIOBJ, [w.HDC, w.HGDIOBJ]), (g, 'DeleteObject', w.BOOL, [w.HGDIOBJ]), (g, 'DeleteDC', w.BOOL, [w.HDC]),
            (g, 'GetDIBits', ctypes.c_int, [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT])):
        f = getattr(lib, fn)
        f.restype, f.argtypes = res, args
    r, c, p = w.RECT(), w.RECT(), w.POINT(0, 0)
    u.GetWindowRect(h, ctypes.byref(r))
    u.GetClientRect(h, ctypes.byref(c))
    u.ClientToScreen(h, ctypes.byref(p))
    W, H = r.right - r.left, r.bottom - r.top
    if W < 100 or H < 100 or c.right < 100 or c.bottom < 100:
        return None, 'the game window has no size'

    def black(im):
        return im is None or max(hi for _, hi in im.convert('RGB').getextrema()) < 16
    im = None
    dc = u.GetWindowDC(h)
    mem = g.CreateCompatibleDC(dc)
    bmp = g.CreateCompatibleBitmap(dc, W, H)
    old = g.SelectObject(mem, bmp)
    try:
        ok = u.PrintWindow(h, mem, 2)   # 2 = what the desktop shows of it, 3D included
        g.SelectObject(mem, old)
        # BITMAPINFOHEADER: 32 bits, top row first
        head = (ctypes.c_uint32 * 10)(40, W, 2 ** 32 - H, 1 | 32 << 16, 0, W * H * 4, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(W * H * 4)
        if ok and g.GetDIBits(mem, bmp, 0, H, buf, head, 0) == H:
            im = Image.frombuffer('RGB', (W, H), buf.raw, 'raw', 'BGRX', 0, 1)
            x, y = p.x - r.left, p.y - r.top   # without the frame
            im = im.crop((x, y, x + c.right, y + c.bottom))
    finally:
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(h, dc)
    if not black(im):
        return im, None
    # off the screen itself, but only where nothing else covers the game
    for fx, fy in ((.5, .5), (.05, .05), (.95, .05), (.05, .95), (.95, .95), (.5, .2), (.5, .8)):
        if u.WindowFromPoint(w.POINT(int(p.x + c.right * fx), int(p.y + c.bottom * fy))) != h:
            return None, 'Windows gave a black picture, and other windows cover the game'
    im = ImageGrab.grab((p.x, p.y, p.x + c.right, p.y + c.bottom), all_screens=True)
    return (None, 'the picture was black') if black(im) else (im.convert('RGB'), None)


def find_me(shots):
    """Where the character is in screenshots taken a quarter turn apart: the part that changes.
    (left, top, right, bottom) in pixels, or None."""
    from PIL import ImageChops, ImageFilter
    w, h = shots[0].size
    sw = 240
    sh = max(1, round(h * sw / w))
    small = [i.convert('L').resize((sw, sh)).filter(ImageFilter.GaussianBlur(0.8)) for i in shots]
    lo = hi = small[0]
    for i in small[1:]:
        lo, hi = ImageChops.darker(lo, i), ImageChops.lighter(hi, i)
    m = ImageChops.subtract(hi, lo).point(lambda v: 255 if v > 22 else 0).filter(ImageFilter.MaxFilter(3)).tobytes()
    seen, best = set(), None
    for y0 in range(sh // 10, sh * 9 // 10):   # blobs in the middle half of the screen
        for x0 in range(sw // 4, sw * 3 // 4):
            k = y0 * sw + x0
            if not m[k] or k in seen:
                continue
            todo, n, l, t, r, b = [k], 0, sw, sh, 0, 0
            seen.add(k)
            while todo:
                k = todo.pop()
                y, x = divmod(k, sw)
                n, l, t, r, b = n + 1, min(l, x), min(t, y), max(r, x), max(b, y)
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    q = ny * sw + nx
                    if sw // 4 <= nx < sw * 3 // 4 and sh // 10 <= ny < sh * 9 // 10 and m[q] and q not in seen:
                        seen.add(q)
                        todo.append(q)
            off = abs((l + r) / 2 - sw / 2) / sw
            score = n * (1 - 2 * off)
            if n > 40 and b - t > sh * 0.08 and off < 0.2 and (not best or score > best[0]):
                best = (score, l, t, r + 1, b + 1)
    if best:
        return tuple(round(v * w / sw) for v in best[1:])


def find_name(im):
    """The character's name tag, which floats over the head: white letters with a black edge, in
    the middle of the screen. (centre x, bottom y) in pixels, or None."""
    from PIL import ImageChops, ImageFilter
    w, h = im.size
    x0, y0, x1, y1 = round(w * .36), round(h * .06), round(w * .64), round(h * .66)
    r, g, b = im.convert('RGB').crop((x0, y0, x1, y1)).split()
    lo, hi = ImageChops.darker(ImageChops.darker(r, g), b), ImageChops.lighter(ImageChops.lighter(r, g), b)
    dark = hi.point(lambda v: 255 if v < 80 else 0).filter(ImageFilter.MaxFilter(5))
    m = ImageChops.darker(lo.point(lambda v: 255 if v > 185 else 0), dark)
    sw, sh = m.size
    d = m.tobytes()
    rows = [sw - d[y * sw:(y + 1) * sw].count(0) for y in range(sh)]
    best = None
    for t in {max(6, round(h * k)) for k in (.009, .012, .016, .021)}:   # letter heights
        for y in range(0, sh - t):
            n = sum(rows[y:y + t])
            if n < t * 5:
                continue
            around = sum(rows[max(0, y - t):y]) + sum(rows[y + t:y + 2 * t])
            score = (n - 1.5 * around) / t ** .5
            if best and score <= best[0]:
                continue
            xs = sorted(k % sw for k in range(y * sw, (y + t) * sw) if d[k])
            l, r_ = xs[len(xs) // 50], xs[-1 - len(xs) // 50]
            mid = (l + r_) / 2
            if abs(mid - sw / 2) < w * .035 and r_ - l > 2.5 * t and score > 0:
                best = (score, x0 + mid, y0 + y + t, y + t, l, r_, t)
    if not best:
        return None
    # down to where the letters really end
    _, mid, bottom, y, l, r_, t = best
    for k in range(y, min(sh, y + t)):
        if sum(1 for v in d[k * sw + int(l):k * sw + int(r_) + 1] if v) < 3:
            break
        bottom += 1
    return mid, bottom + 2   # and the black edge


def aim(im, shots=None):
    """(centre x, top of the head, height of the character) as well as it can be told."""
    w, h = im.size
    n = find_name(im)
    if n:
        # the camera looks at the upper body, so the head is as far over the middle as he is tall
        return n[0], n[1] + h * .008, max(h * .12, min(h * .8, (h * .5 - n[1]) / .4)), True
    box = find_me(shots) if shots else None
    if box:
        return (box[0] + box[2]) / 2, box[1], box[3] - box[1], False
    return w / 2, h * .3, h * .45, False


def cutout(im, cx, top, side, size):
    """A square of the picture: its middle, top edge and width. Keeps a cut-out background."""
    from PIL import Image
    side = max(24, min(side, im.width, im.height))
    x, y = max(0, min(cx - side / 2, im.width - side)), max(0, min(top, im.height - side))
    clear = im.mode == 'RGBA'
    im = im.convert('RGBa' if clear else 'RGB').resize((size, size), Image.Resampling.LANCZOS, box=(x, y, x + side, y + side))
    return im.convert('RGBA') if clear else im


def head_frame(at):
    cx, y, tall, _ = at
    return [cx, y - tall * .05, tall * .5]


class Cutter:
    """Cuts a person out of a picture: the U2-Net p model (Apache 2.0), run on this PC."""
    URL = 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx'
    SHA = '309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8'
    run, used = None, 0

    @classmethod
    def there(cls):
        return os.path.isfile(os.path.join(DATA, 'u2netp.onnx')) and importlib.util.find_spec('onnxruntime') is not None

    @classmethod
    def ready(cls):
        """Installs what is missing, once. None, or why it can't."""
        cls.used = time.time()
        if cls.run:
            return None
        try:
            if importlib.util.find_spec('onnxruntime') is None or importlib.util.find_spec('numpy') is None:
                log.info('Installing the background remover (about 40 MB, once)...')
                subprocess.run([sys.executable, '-m', 'pip', 'install', '--user', '-q', '--disable-pip-version-check', 'numpy', 'onnxruntime'], check=True)
                importlib.invalidate_caches()
            path = os.path.join(DATA, 'u2netp.onnx')
            if not os.path.isfile(path):
                with urllib.request.urlopen(cls.URL, timeout=60) as r:
                    body = r.read()
                if hashlib.sha256(body).hexdigest() != cls.SHA:
                    return 'the downloaded model is not the right file'
                with open(path + '.tmp', 'wb') as f:
                    f.write(body)
                os.replace(path + '.tmp', path)
            import onnxruntime
            o = onnxruntime.SessionOptions()
            o.intra_op_num_threads = 2   # leave the game its processor
            o.enable_cpu_mem_arena = False
            cls.run = onnxruntime.InferenceSession(path, o, providers=['CPUExecutionProvider'])
        except Exception as e:
            log.warning('background remover: %s: %s', type(e).__name__, e)
            return '%s: %s' % (type(e).__name__, str(e)[:200])

    @classmethod
    def mask(cls, im):
        """How much each pixel belongs to the person, as a grey picture."""
        import numpy as np
        from PIL import Image
        im2 = im.convert('RGB').resize((320, 320), Image.Resampling.LANCZOS)
        im2 = relight(im2, light_curve(im2))   # a dark scene: bring it up first
        a = np.asarray(im2, dtype=np.float32)
        a = (a / max(float(a.max()), 1) - (.485, .456, .406)) / (.229, .224, .225)
        r = cls.run.run(None, {cls.run.get_inputs()[0].name: a.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
        r = (r - r.min()) / max(float(r.max() - r.min()), 1e-6)
        return Image.fromarray((r * 255).astype(np.uint8)).resize(im.size, Image.Resampling.LANCZOS)


def person(im, at):
    """(the picture with the background clear, the frame for head and shoulders), or None."""
    import numpy as np
    from PIL import Image
    W, H = im.size
    cx, y, tall, _ = at

    def box(mid, top, side):
        side = int(min(side, W, H))
        l, t = int(max(0, min(mid - side / 2, W - side))), int(max(0, min(top, H - side)))
        return l, t, l + side, t + side
    # 1: the whole body, from just under the name tag
    b1 = box(cx, y, tall * 1.6)
    m1 = Cutter.mask(im.crop(b1))
    z = 160
    small = np.asarray(m1.resize((z, z))) > 128
    # the blob nearest the middle: a Trust next to him is another one
    seen, best = np.zeros((z, z), bool), None
    mid = (cx - b1[0]) / (b1[2] - b1[0]) * z
    for sy, sx in zip(*np.nonzero(small)):
        if seen[sy, sx]:
            continue
        todo, blob = [(sy, sx)], []
        seen[sy, sx] = True
        while todo:
            q = todo.pop()
            blob.append(q)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ny, nx = q[0] + dy, q[1] + dx
                if 0 <= ny < z and 0 <= nx < z and small[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    todo.append((ny, nx))
        c = np.array(blob)
        score = len(c) * max(0, 1 - 2.5 * abs(np.median(c[:, 1]) - mid) / z)
        if len(c) > z and (best is None or score > best[0]):
            best = (score, c)
    if best is None or best[0] <= 0:
        return None
    c, k = best[1], (b1[2] - b1[0]) / z
    top, bottom = c[:, 0].min(), c[:, 0].max()
    size = bottom - top + 1
    if size < z * .2:
        return None
    # the neck: where he is narrowest below the widest part of the head
    wide = np.array([np.count_nonzero(c[:, 0] == r) for r in range(top, bottom + 1)], float)
    wide = np.convolve(np.pad(wide, 2, 'edge'), np.ones(5) / 5, 'valid')
    i0, i1 = max(2, int(size * .05)), max(4, int(size * .22))
    crown = i0 + int(np.argmax(wide[i0:i1]))
    j1 = max(crown + 2, int(size * .42))
    neck = crown + int(np.argmin(wide[crown:j1]))
    side = max(size * .38, min(neck * 2.3, size * .7))
    head = c[c[:, 0] < top + max(3, neck)]
    f = [b1[0] + (head[:, 1].min() + head[:, 1].max() + 1) / 2 * k, b1[1] + top * k - side * k * .08, side * k]
    # 2: again, closer, for a finer edge
    alpha = Image.new('L', (W, H))
    keep = np.zeros((z, z), np.uint8)
    keep[c[:, 0], c[:, 1]] = 255
    from PIL import ImageChops, ImageFilter
    near = Image.fromarray(keep).filter(ImageFilter.MaxFilter(7)).resize(m1.size)
    m1 = ImageChops.darker(m1, near)
    alpha.paste(m1, b1[:2])
    b2 = box(f[0], max(f[1], b1[1]), f[2] * 1.3)
    m2 = ImageChops.darker(Cutter.mask(im.crop(b2)), near.crop((b2[0] - b1[0], b2[1] - b1[1], b2[2] - b1[0], b2[3] - b1[1])))
    o1, o2 = np.asarray(alpha.crop(b2)) > 128, np.asarray(m2) > 128
    if (o1 & o2).sum() > .75 * max(1, (o1 | o2).sum()):   # they agree
        alpha.paste(m2, b2[:2])
    alpha = alpha.point(lambda v: max(0, min(255, round((v - 50) * 1.6))))   # no orange rim
    out = im.convert('RGB')
    out.putalpha(alpha)
    return out, [float(v) for v in f]


class Face:
    """Finds a face and how straight it looks at the camera: YuNet (MIT, 230 KB), run on this PC."""
    URL = 'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx'
    SHA = '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4'
    run = None

    @classmethod
    def ready(cls):
        """After Cutter.ready, which installs what both need."""
        if cls.run:
            return None
        try:
            path = os.path.join(DATA, 'yunet.onnx')
            if not os.path.isfile(path):
                with urllib.request.urlopen(cls.URL, timeout=60) as r:
                    body = r.read()
                if hashlib.sha256(body).hexdigest() != cls.SHA:
                    return 'the downloaded model is not the right file'
                with open(path + '.tmp', 'wb') as f:
                    f.write(body)
                os.replace(path + '.tmp', path)
            import onnxruntime
            o = onnxruntime.SessionOptions()
            o.intra_op_num_threads = 2
            o.enable_cpu_mem_arena = False
            cls.run = onnxruntime.InferenceSession(path, o, providers=['CPUExecutionProvider'])
        except Exception as e:
            log.warning('face finder: %s: %s', type(e).__name__, e)
            return '%s: %s' % (type(e).__name__, str(e)[:200])

    @classmethod
    def front(cls, r):
        """0 (no face) to 1 (a clear face, straight on) for one picture of prepare()."""
        import numpy as np
        from PIL import Image
        x, y, z = r['frame']
        im = cutout(r['im'].convert('RGB'), x, y - z * .1, z * 1.2, 400)
        im = relight(im, light_curve(im))
        big = Image.new('RGB', (640, 640))
        big.paste(im, (120, 120))
        a = np.asarray(big, dtype=np.float32)[:, :, ::-1].transpose(2, 0, 1)[None]
        names = [o.name for o in cls.run.get_outputs()]
        got = dict(zip(names, cls.run.run(None, {cls.run.get_inputs()[0].name: np.ascontiguousarray(a)})))
        best = 0
        for s in (8, 16, 32):
            p = np.sqrt(np.clip(got['cls_%d' % s][0, :, 0], 0, 1) * np.clip(got['obj_%d' % s][0, :, 0], 0, 1))
            i = int(p.argmax())
            if p[i] < .5:
                continue
            k = got['kps_%d' % s][0, i].reshape(5, 2)   # eyes, nose, corners of the mouth
            eyes = abs(k[1, 0] - k[0, 0])
            off = abs(k[2, 0] - (k[0, 0] + k[1, 0]) / 2) / max(eyes, 1e-3)   # the nose, off the middle
            best = max(best, float(p[i]) * max(0, 1 - off))
        return best


def pick_front(pics):
    """The picture that faces us. pics: {turn: a picture of prepare()}, turn 2 = half way round.
    Without a face (a helmet): turn 2, since the game's camera starts behind the character."""
    s = {i: Face.front(r) if Face.run else 0 for i, r in pics.items()}
    i = max(s, key=lambda k: s[k])
    if s[i] >= .4:
        return i, 'face %d%%' % round(100 * s[i])
    return (2, 'no face seen, took the one half way round') if 2 in pics else (None, 'no face seen')


def prepare(pics):
    """For each picture: the plain one, the cut-out one (or None) and the head-and-shoulders frame."""
    res = []
    for im in pics:   # each is aimed by itself: the camera can drift while he turns
        at, got = aim(im, pics), None
        if Cutter.run:
            try:
                got = person(im, at)
            except Exception:
                log.exception('cut-out')
        res.append({'im': im, 'cut': got and got[0], 'frame': got[1] if got else head_frame(at), 'sure': bool(got) or at[3]})
    # the same size in all four: he doesn't grow while he turns
    sides = sorted(r['frame'][2] for r in res if r['cut'])
    if sides:
        for r in res:
            if r['cut']:
                m = sides[len(sides) // 2]
                r['frame'][1] += r['frame'][2] * .08 - m * .08
                r['frame'][2] = m
    return res


# what goes behind and around a portrait; the first of each is the default
BACKS = {'crystal': 'Crystal light', 'night': 'Moonlit night', 'sunset': 'Desert sunset', 'forest': 'Deep forest', 'map': 'Old map',
         'white': 'White', 'dark': 'Dark', 'clear': 'None (see-through)', 'game': 'The game itself'}
EDGES = {'gold': 'Gold', 'silver': 'Silver', 'blue': 'Crystal blue', 'red': 'Crimson', 'none': 'No border'}


def scenery(kind, z):
    """A drawn background, z pixels square. Always the same picture for the same kind."""
    from PIL import Image, ImageDraw, ImageFilter
    import random
    rnd = random.Random(kind)

    def fade(*stops):
        im = Image.new('RGB', (1, 256))
        for y in range(256):
            t = y / 255 * (len(stops) - 1)
            i = min(int(t), len(stops) - 2)
            im.putpixel((0, y), tuple(round(a + (b - a) * (t - i)) for a, b in zip(stops[i], stops[i + 1])))
        return im.resize((z, z), Image.Resampling.BICUBIC)

    def glow(im, x, y, r, col, a):
        m = Image.new('L', (z, z))
        ImageDraw.Draw(m).ellipse(((x - r) * z, (y - r) * z, (x + r) * z, (y + r) * z), fill=a)
        im.paste(Image.new('RGB', (z, z), col), (0, 0), m.filter(ImageFilter.GaussianBlur(z * r * .45)))

    def hills(im, base, rough, col):
        pts, y = [(0, z)], base
        for i in range(13):
            y = max(base - rough, min(base + rough, y + rnd.uniform(-rough, rough) * .8))
            pts.append((i * z / 12, y * z))
        ImageDraw.Draw(im).polygon(pts + [(z, z)], fill=col)
    if kind == 'white':
        return Image.new('RGB', (z, z), '#ffffff')
    if kind == 'crystal':
        im = fade((14, 20, 66), (34, 84, 160), (120, 205, 235))
        glow(im, .5, .55, .42, (215, 245, 255), 190)
        for x, w, h, lean in ((.02, .13, .72, .05), (.16, .1, .48, -.03), (.98, .14, .8, -.06), (.84, .1, .52, .03), (.3, .07, .3, .03), (.72, .07, .33, -.02)):
            tip, l, r, sh = ((x + lean) * z, (1 - h) * z), ((x - w / 2) * z, (1 - h * .72) * z), ((x + w / 2) * z, (1 - h * .7) * z), Image.new('RGBA', (z, z))
            d = ImageDraw.Draw(sh)
            mid = ((x + w * .1) * z, (1 - h * .62) * z)
            d.polygon([tip, l, ((x - w * .4) * z, z), (mid[0], z), mid], fill=(190, 235, 255, 150))
            d.polygon([tip, mid, (mid[0], z), ((x + w * .4) * z, z), r], fill=(70, 140, 215, 170))
            d.line([tip, mid, (mid[0], z)], fill=(240, 252, 255, 210), width=max(1, z // 160))
            im.paste(sh, (0, 0), sh)
        return im
    if kind == 'night':
        im = fade((8, 10, 34), (28, 34, 88), (84, 74, 140))
        d = ImageDraw.Draw(im)
        for _ in range(90):
            x, y, r = rnd.random() * z, rnd.random() * z * .7, rnd.uniform(.4, 1.5) * z / 256
            d.ellipse((x - r, y - r, x + r, y + r), fill=(rnd.randint(190, 255),) * 2 + (255,))
        glow(im, .76, .24, .26, (190, 205, 255), 130)
        ImageDraw.Draw(im).ellipse((.63 * z, .11 * z, .89 * z, .37 * z), fill=(236, 240, 255))
        hills(im, .72, .1, (30, 30, 70))
        hills(im, .85, .07, (14, 15, 40))
        return im
    if kind == 'sunset':
        im = fade((70, 40, 105), (205, 85, 85), (250, 170, 85), (255, 220, 150))
        glow(im, .28, .56, .3, (255, 240, 190), 210)
        ImageDraw.Draw(im).ellipse((.18 * z, .46 * z, .38 * z, .66 * z), fill=(255, 246, 215))
        hills(im, .7, .06, (178, 92, 72))
        hills(im, .83, .05, (112, 54, 62))
        return im
    if kind == 'forest':
        im = fade((26, 66, 48), (66, 122, 70), (150, 185, 100))
        glow(im, .5, .3, .4, (232, 248, 175), 150)
        for depth, col in ((.35, (52, 98, 62)), (.7, (30, 68, 48)), (1, (15, 40, 32))):
            d = ImageDraw.Draw(im)
            for _ in range(5):
                x, w = rnd.random() * z, z * .035 * (1 + depth)
                if depth == 1 and .25 * z < x < .75 * z:
                    x = x - .5 * z if x > .5 * z else x + .5 * z
                d.polygon([(x - w * .6, 0), (x + w * .6, 0), (x + w, z), (x - w, z)], fill=col)
            im = im.filter(ImageFilter.GaussianBlur(z / 256 * (1 - depth) * 3))
        glow(im, .5, .32, .3, (240, 250, 190), 90)
        return im
    if kind == 'map':
        im = fade((226, 203, 158), (214, 186, 136), (196, 164, 112))
        d, ink = ImageDraw.Draw(im), (150, 112, 66)
        for i in range(1, 6):
            d.line((i * z / 6, 0, i * z / 6, z), fill=(200, 172, 124))
            d.line((0, i * z / 6, z, i * z / 6), fill=(200, 172, 124))
        for cx, cy, r in ((.16, .3, .2), (.86, .66, .26), (.78, .1, .13)):   # coasts
            pts = []
            for i in range(26):
                a, q = i / 26 * 6.2832, r * rnd.uniform(.78, 1.15)
                pts.append(((cx + q * math.cos(a)) * z, (cy + q * math.sin(a)) * z))
            d.polygon(pts, fill=(188, 156, 104))
            d.line(pts + pts[:1], fill=ink, width=max(1, z // 130), joint='curve')
        x, y, r = .14 * z, .83 * z, .1 * z   # compass
        for i in range(8):
            a, q = i * math.pi / 4, r * (1 if i % 2 == 0 else .55)
            d.polygon([(x + q * math.cos(a), y + q * math.sin(a)), (x + r * .18 * math.cos(a + 1.2), y + r * .18 * math.sin(a + 1.2)),
                       (x + r * .18 * math.cos(a - 1.2), y + r * .18 * math.sin(a - 1.2))], fill=ink)
        return im
    return fade((58, 60, 70), (32, 33, 40))   # dark


def light_curve(im, mask=None, light=0):
    """A brightness curve (256 values) that brings a dark character up to a well-lit one: his
    darkest and lightest parts go to black and white, his middle tone to a set brightness.
    light: steps brighter (+) or darker (-) than that."""
    h = im.convert('L').histogram(mask)
    n = sum(h)
    if n < 50:
        return None

    def at(p):
        c = 0
        for v, k in enumerate(h):
            c += k
            if c >= n * p:
                return v
        return 255
    lo, mid, hi = at(.01) * .8, at(.5), at(.985)
    hi = max(hi, lo + 60)   # not more than about four times brighter: that would be only noise
    m = max(.02, min(.98, (mid - lo) / (hi - lo)))
    want = max(.12, min(.85, .45 * 1.18 ** light))
    g = max(.35, min(1.6, math.log(want) / math.log(m)))
    if light == 0 and g > 1:
        g = 1   # bright enough already: leave it
    return [round(255 * max(0, min(1, (v - lo) / (hi - lo))) ** g) for v in range(256)]


def relight(im, curve):
    from PIL import Image, ImageEnhance
    if not curve:
        return im
    rgb = im.convert('RGB').point(curve * 3)
    rgb = ImageEnhance.Color(rgb).enhance(1.12)   # lifting the shadows washes colours out a little
    if im.mode == 'RGBA':
        rgb = Image.merge('RGBA', (*rgb.split(), im.getchannel('A')))
    return rgb


def finish(r, f, back, edge, z=320, light=0):
    """The portrait: the cut-out r['cut'] (or the plain picture) in frame f, on a background, with a border."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    if not r['cut']:
        back = 'game'
    # the light is measured on the character alone (or the middle of the picture without a cut-out)
    if r['cut']:
        who = cutout(r['cut'], *f, z)
        curve = light_curve(who, who.getchannel('A').point(lambda v: 255 if v > 200 else 0), light)
    else:
        q = Image.new('L', (z, z))
        ImageDraw.Draw(q).ellipse((z * .2, z * .1, z * .8, z), fill=255)
        curve = light_curve(cutout(r['im'].convert('RGB'), *f, z), q, light)
    if back == 'game':
        im = relight(cutout(r['im'].convert('RGB'), *f, z), curve).convert('RGBA')
    else:
        who = relight(who, curve)
        if back == 'clear':
            im = who
        else:
            im = scenery(back, z).convert('RGBA')
            # a soft shadow lifts him off the background
            sh = Image.new('L', (z, z))
            sh.paste(who.getchannel('A').filter(ImageFilter.GaussianBlur(z / 40)).point(lambda v: v * 9 // 20), (0, z // 80))
            im.paste((0, 0, 0, 255), (0, 0), sh)
            im.alpha_composite(who)
    if edge == 'none' or edge not in EDGES:
        return im
    # drawn four times as large, for smooth corners
    k, w, rad = 4, z * 4 // 26, z * 4 // 14
    big = z * k
    cols = {'gold': ('#5c3d0c', '#f7d774', '#b8842a'), 'silver': ('#3c4048', '#f2f4f8', '#8d95a3'),
            'blue': ('#0d2350', '#8fdcff', '#2f74c8'), 'red': ('#3a0710', '#f08a86', '#a11f30')}[edge]
    ring = Image.new('RGBA', (big, big))
    d = ImageDraw.Draw(ring)
    for inset, col in ((0, cols[0]), (w * .14, cols[2]), (w * .34, cols[1]), (w * .62, cols[2]), (w * .86, cols[0])):
        i = int(inset)
        d.rounded_rectangle((i, i, big - 1 - i, big - 1 - i), max(2, rad - i), fill=col)
    d.rounded_rectangle((w, w, big - 1 - w, big - 1 - w), max(2, rad - w), fill=(0, 0, 0, 0))
    ring = ring.resize((z, z), Image.Resampling.LANCZOS)
    mask = Image.new('L', (big, big))
    ImageDraw.Draw(mask).rounded_rectangle((2, 2, big - 3, big - 3), rad, fill=255)
    im.putalpha(ImageChops.darker(im.getchannel('A'), mask.resize((z, z), Image.Resampling.LANCZOS)))
    im.alpha_composite(ring)
    return im


def sheet(pics, s=360):
    """Up to four pictures, numbered, two by two."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGB', (2 * s + 24, 2 * s + 24), '#191919')
    d = ImageDraw.Draw(im)
    for i, p in enumerate(pics):
        x, y = 8 + i % 2 * (s + 8), 8 + i // 2 * (s + 8)
        d.rectangle((x, y, x + s - 1, y + s - 1), fill='#393a41')
        im.paste(p, (x, y), p if p.mode == 'RGBA' else None)
        d.rectangle((x, y, x + 46, y + 46), fill='#191919')
        d.text((x + 23, y + 23), str(i + 1), fill='#efefef', font=ImageFont.load_default(32), anchor='mm')
    return im


def night_chart(name, rows):
    """EP an hour and DPS over the night, one above the other. rows: [time, ep, dps]."""
    from PIL import Image, ImageDraw, ImageFont
    W, H, L, R = 1000, 640, 84, 30
    im = Image.new('RGB', (W, H), '#191919')
    d = ImageDraw.Draw(im)
    big, mid, tiny = (ImageFont.load_default(z) for z in (26, 20, 17))
    d.text((L, 16), '%s, overnight' % name, fill='#efefef', font=big)
    t0, t1 = rows[0][0], max(rows[-1][0], rows[0][0] + 600)

    def px(t):
        return L + (W - L - R) * (t - t0) / (t1 - t0)
    for k, (title, col, top) in enumerate((('EP per hour', '#338ced', 64), ('Party DPS', '#e76624', 336))):
        v = [r[k + 1] or 0 for r in rows]
        hi = max(v) or 1
        step = 10 ** (len(str(int(hi))) - 1)
        step = next(s for s in (step / 5, step / 2, step, step * 2, step * 5) if hi / s <= 4)
        hi = step * -(-hi // step)
        y0, y1 = top + 226, top + 40
        d.text((L, top + 4), title, fill='#efefef', font=mid)
        n = 0
        while n <= hi + 1e-9:
            y = y0 - (y0 - y1) * n / hi
            d.line((L, y, W - R, y), fill='#383838')
            d.text((L - 10, y), short(n), fill='#9c9c9c', font=tiny, anchor='rm')
            n += step
        pts = [(px(r[0]), y0 - (y0 - y1) * a / hi) for r, a in zip(rows, v)]
        run = [pts[0]]   # a gap of over 25 min is a gap in the line too
        for i in range(1, len(pts) + 1):
            if i == len(pts) or rows[i][0] - rows[i - 1][0] > 1500:
                if len(run) > 1:
                    d.line(run, fill=col, width=4, joint='curve')
                else:
                    d.ellipse((run[0][0] - 4, run[0][1] - 4, run[0][0] + 4, run[0][1] + 4), fill=col)
                run = []
            if i < len(pts):
                run.append(pts[i])
        i = v.index(max(v))
        if v[i]:
            x, y = pts[i]
            d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=col, outline='#191919', width=2)
            d.text((min(max(x, L + 40), W - R - 40), y - 10), 'best ' + short(v[i]), fill='#efefef', font=tiny, anchor='mb')
    h = max(1, round((t1 - t0) / 3600 / 6))
    t = (int(t0) // 3600 + 1) * 3600
    while t <= t1:
        if time.localtime(t).tm_hour % h == 0:
            d.text((px(t), H - 48), time.strftime('%I %p', time.localtime(t)).lstrip('0'), fill='#9c9c9c', font=tiny, anchor='mt')
        t += 3600
    return im


class Note(str):
    """An alert's text, with its kind and the character it is about."""
    kind = who = ''


LOW_NAMES = {'prism_powder': 'Prism Powder', 'silent_oil': 'Silent Oil', 'red_curry': 'Red Curry', 'reraise3': 'Reraise III', 'instant_warp': 'Instant Warp'}


class Watcher:
    """Turns the statuses into alerts. Each alert comes once, until the state clears."""
    IDLE, ITEM_GAP = 300, 600

    def __init__(self, off=(), low=None):
        self.low = dict(low or DEFAULTS['low'])
        self.seen, self.first, self.flags, self.quiet, self.off = {}, {}, {}, {}, set(off)

    def step(self, statuses, watched, now):
        for n, s in statuses.items():
            if age(s, now) <= FRESH:
                if n not in self.seen or now - self.seen[n] > OFFLINE_ALERT:
                    self.first[n] = now
                self.seen[n] = now
        res = []
        for n in watched:
            if statuses.get(n) and n in self.seen:   # online since the bot started
                self.one(n, statuses[n], now, res)
        return res

    def one(self, n, s, now, res):
        new = n not in self.flags
        fl = self.flags.setdefault(n, {})
        zone = place(s)

        def say(kind, text, always=False):
            if s.get('shutdown') and kind in ('start', 'stop', 'idle'):
                return   # on the way to bed: of course the farm stopped
            if kind not in self.off and (always or now >= self.quiet.get(n, 0)):
                x = Note(text)
                x.kind, x.who = kind, n
                res.append(x)

        def flag(kind, cond, text):
            if cond and not fl.get(kind):
                say(kind, text)
                fl['told_' + kind] = True
            fl[kind] = bool(cond)
        gone = now - self.seen[n] > OFFLINE_ALERT
        # another character logged in since: a character change, not a crash
        swapped = any(o != n and now - t <= FRESH and self.first.get(o, 0) > self.seen[n] for o, t in self.seen.items())
        flag('gone', gone and not swapped, '🌙 **%s** is home and the game on %s is closed. Good night, kupo!' % (n, PC) if s.get('shutdown') == CLOSING else '💤 **%s** vanished from %s %d min ago! The game closed, crashed or logged out, kupo.' % (
            n, zone, (now - self.seen[n]) // 60))
        if age(s, now) > FRESH:
            return
        if fl.pop('told_gone', None):
            say('back', '👋 **%s** is back, in %s. Welcome home, kupo!' % (n, zone), True)
        if not new and s.get('shutdown_failed') and fl.get('no_bed') != s['shutdown_failed']:
            say('stop', '⚠️ **%s** could not be shut down: %s. The game is still on, kupo.' % (n, s['shutdown_failed']), True)
        fl['no_bed'] = s.get('shutdown_failed')
        flag('dead', s.get('status') == 'dead', '💀 **%s** has fallen in %s, kupo!' % (n, zone))
        m = re.match(r'(\d+)/(\d+)$', str(s.get('inventory')))
        flag('full', m and int(m.group(2)) > 0 and int(m.group(1)) >= int(m.group(2)), "🎒 **%s**'s bags are stuffed (%s), kupo!" % (n, s.get('inventory')))
        left = abyssea(s, now)
        flag('visitant', left is not None and left < 600, '🌀 **%s** has only %d min left in %s, kupo!' % (n, (left or 0) // 60, zone))
        if pace(s) and s.get('idle', 0) < 60:
            fl['pace'] = pace(s)
        tail = '\n' + fl['pace'] if fl.get('pace') else ''

        def ended(secs):   # v1.45.0: why, when AutoAttack just said so
            e = s.get('farm_end') or {}
            return '\n' + ('🏁 Completed: ' if end_why(str(e.get('why')))[0] else 'Why: ') + end_why(str(e.get('why')))[1] if now - (e.get('at') or 0) < secs else ''

        # farms (AA's farm status)
        f = farm_info(s, now)
        live = bool(f and f['running'] and f['age'] < 90)
        item = f.get('item') if f else None
        name = '%s farm' % item if item else 'farm'
        have = f.get('have') if f else None
        if not s.get('shutdown'):
            self.more(n, s, now, fl, f, live, say, zone)
        if live:
            if fl.get('farm') != f['farm']:
                if not new:
                    say('start', '🌾 **%s** set out on the %s in %s%s. Good hunting, kupo!' % (
                        n, name, zone, ' (%d so far)' % have if have is not None else ''), True)
                fl.update(farm=f['farm'], have=have, item_at=0)
            elif have is not None and fl.get('have') is not None and have > fl['have'] and now - fl.get('item_at', 0) > self.ITEM_GAP:
                say('item', '✨ **%s** got %s: %d now%s, kupo!' % (n, item, have, ' of %d' % f['want'] if f.get('want') else ''), True)
                fl.update(have=have, item_at=now)
            fl['farm_seen'] = now
        elif fl.get('farm') and (not f or not f['running'] or f['age'] > FARM_STALE):
            fl['farm'] = None
            say('stop', ("🌾 **%s**'s %s has stopped%s, kupo!" if not (f and f['running']) else
                         "🔇 **%s**'s %s%s has gone quiet: no word from AutoAttack for 3 min, kupo!") % (
                n, name, ' (%d so far)' % have if have is not None else '') + ended(600) + tail)

        # aa fight / pull / assist and the other farms (not the steps of a farm above)
        a = s.get('aa') or {}
        if live or now - fl.get('farm_seen', 0) < 120:
            fl['aa'], fl['aa_last'] = None, a.get('since')   # AA's pulls for a farm step
            return
        key = (a.get('mode'), a.get('what')) if a.get('mode') else None
        idle = s.get('idle', 0) > self.IDLE and a.get('mode') != 'farm'   # a farm may wait for its pop
        if key and key != fl.get('aa') and not idle:
            if not new and fl.get('aa_last') != a.get('since'):
                what = a.get('what')
                txt = 'farming ' + farming(a) if a['mode'] == 'farm' else doing(a) + ((
                    ' ' if str(what).startswith('with ') else ', hunting ') + what if what else '')
                say('start', (('🦇' if a.get('what') == 'tomb' else '🐉') + ' **%s** started %s, in %s now. Good hunting, kupo!' if a['mode'] == 'farm' else
                              '⚔️ **%s** started %s in %s. Let the EP flow, kupo!') % (n, txt[:200], zone), True)
            fl.update(aa=key, aa_last=a.get('since'), beads=a.get('beads') or 0)
        elif fl.get('aa') and (idle or not key):
            say('idle' if idle else 'stop', ('⏸️ **%s** has had nothing to fight for 5 min (%s), kupo!' if idle else "🛑 **%s**'s %s has stopped, kupo!") % (
                n, doing({'mode': fl['aa'][0]})) + (ended(600) if fl['aa'][0] == 'farm' and not idle else '') + tail)
            fl['aa'] = None
        if fl.get('aa') and (a.get('beads') or 0) > fl.get('beads', 0):
            say('item', '✨ **%s** earned {:,} escha beads: {:,} from %d dragon%s so far, kupo!'.format(a['beads'] - fl['beads'], a['beads']) % (n, a.get('dragons') or 1, '' if (a.get('dragons') or 1) == 1 else 's'), True)
            fl['beads'] = a['beads']

    def more(self, n, s, now, fl, f, live, say, zone):
        """v1.17.0: stuck, ep, low, reraise, party."""
        a, dead = s.get('aa') or {}, s.get('status') == 'dead'
        fighting = not live and a.get('mode') in ('fight', 'pull', 'assist')
        farm = live or a.get('mode') == 'farm'
        busy = fighting or farm

        def once(kind, key, cond, text):   # held back while quiet, not lost
            if not cond:
                fl.pop('x_' + key, None)
            elif not fl.get('x_' + key) and now >= self.quiet.get(n, 0):
                fl['x_' + key] = True
                say(kind, text)
        if fl.get('zone') != s.get('zone'):
            fl.update(zone=s.get('zone'), zoned=now)
        zoned = now - fl['zoned']

        # v1.34.0: "in an event" for 90 s in the middle of a farm: a menu that hangs (12-31, 02:06 and 02:10)
        if s.get('status') != 'event':
            fl['menu_at'] = None
        else:
            fl['menu_at'] = fl.get('menu_at') or now
        once('menu', 'menu', farm and fl['menu_at'] and now - fl['menu_at'] >= 90,
             '🪤 **%s** has been in a menu in %s for %d s, in the middle of a farm. Stuck, kupo?' % (n, zone, now - (fl['menu_at'] or now)))

        # v1.37.0 (Mark, 12-31 20:33): the game's memory. Each warning once, until there is clearly room again
        used, most = MEMORY.get(n) or (None, None)
        if used and most:
            left = most - MEM_EDGE - used
            size = '%.1f of %d GB' % (used / 1024, most // 1024)
            once('memory', 'mem', 50 <= left < 500 or left < 650 and fl.get('x_mem'),
                 "🟡 **%s**'s game is getting big: %s, about %d MB left until it can crash. Restart it when it suits you, kupo!" % (n, size, left // 10 * 10))
            once('memory', 'mem_red', left < 50 or left < 200 and fl.get('x_mem_red'),
                 "🔴 **%s**'s game is nearly out of memory (%s) and can crash any time. Restart it soon, kupo!" % (n, size))

        # a farm that says it runs, and nothing comes of it
        if farm:
            lines = ' '.join((f or {}).get('lines') or [])
            sig = (s.get('zone'), (s.get('totals') or {}).get('kills'), a.get('beads'), a.get('dragons')) + (
                tuple(str(f.get(k)) for k in ('done', 'got', 'have', 'now', 'missing')) if live else ())
            if sig != fl.get('sig') or s.get('status') == 'engaged' and s.get('idle', 0) < 60 or dead or 'spawns in at least' in lines:
                fl.update(sig=sig, sig_at=now)
            most = 45 if not (live and f.get('item')) else 40 if 'wait' in lines else 15   # dragons and timed pops take a while
            once('stuck', 'stuck', now - fl['sig_at'] > most * 60, "🧱 **%s**'s farm says it runs, but nothing died and no step got done for %d min (%s)%s. Stuck, kupo?" % (
                n, most, zone, ': ' + f['now'] if live and f.get('now') else ''))
        else:
            fl.pop('sig', None)
            fl.pop('x_stuck', None)

        # EP/hr well under what this camp gave; the rate itself is over 10 minutes
        rate = (s.get('rates') or {}).get('ep') or 0
        if not fighting or fl.get('ep_zone') != s.get('zone'):
            fl.update(ep=[], ep_zone=s.get('zone'), ep_low=None)
            fl.pop('x_ep', None)
        else:
            old = sorted(v for t, v in fl['ep'] if now - t > 600)
            usual = old[len(old) // 2] if len(old) >= 10 else 0
            if usual >= 3000 and rate < usual * 0.6:
                fl['ep_low'] = fl.get('ep_low') or now
                if now - fl['ep_low'] > 1800:   # that's how it is now
                    fl.update(ep=[], ep_low=None)
            else:
                fl['ep_low'] = None
                if rate and (not fl['ep'] or now - fl['ep'][-1][0] >= 55):
                    fl['ep'] = [x for x in fl['ep'] if now - x[0] < 3600] + [(now, rate)]
            once('ep', 'ep', fl['ep_low'] and now - fl['ep_low'] >= 300 and s.get('idle', 0) <= self.IDLE,
                 "📉 **%s**'s EP is down to {:,}/hr, it was about {:,}/hr here, kupo!".format(int(rate), int(usual)) % n)

        # supplies; in a fight group only when they were there before
        short = []
        for k, least in self.low.items():
            c = s.get(k)
            if not isinstance(c, (int, float)) or c > least:
                if c is not None:
                    fl['had_' + k] = True
                    fl.pop('low_' + k, None)
            elif not fl.get('low_' + k) and now >= self.quiet.get(n, 0) and (live or busy and fl.get('had_' + k)):
                fl['low_' + k] = True
                short.append(k)
        if short:
            say('low', '🧪 **%s** is running low: %s, kupo!' % (n, ', '.join('**%d** %s' % (s[k], LOW_NAMES.get(k, k)) for k in self.low if fl.get('low_' + k))))

        # Reraise: only when it was on before
        if 'Reraise' in (s.get('buffs') or []):
            fl.update(rr=True, rr_off=None)
        elif dead or not busy or zoned < 60:
            fl['rr_off'] = None
        elif fl.get('rr'):
            fl['rr_off'] = fl.get('rr_off') or now
            if now - fl['rr_off'] >= 120 and now >= self.quiet.get(n, 0):
                fl['rr'] = False
                c = s.get('reraise3')
                say('reraise', '🪽 **%s** has no Reraise any more (%s), kupo!' % (n, '%d Reraise III in the bag' % c if c else 'and no Reraise III in the bag'))

        # the party: players only. A Trust out of sight looks like one, so a name once seen as a Trust stays one.
        trusts, mates = fl.setdefault('trusts', set()), fl.setdefault('mates', {})
        party = s.get('party') or []
        trusts.update(m['name'] for m in party if m.get('trust'))
        here = {m['name']: m for m in party if m['name'] not in trusts}
        for t in trusts:
            mates.pop(t, None)
        lost = []
        for name, m in here.items():
            q = mates.setdefault(name, {'since': now})
            q['last'] = now
            if m.get('hpp') == 0 and not m.get('away') and zoned > 20:
                q['down'] = q.get('down') or now
                if now - q['down'] >= 8 and not q.get('told'):
                    q['told'] = True
                    say('party', '☠️ **%s** is down in %s, kupo!' % (name, zone))
            elif m.get('hpp'):
                q['down'] = q['told'] = None
        for name in [x for x in mates if x not in here]:
            q = mates[name]
            if now - q['last'] >= 30:
                del mates[name]
                if busy and zoned > 60 and q['last'] - q['since'] >= 60:
                    lost.append(name)
        if lost:
            say('party', '👥 The party broke up: %s are gone, kupo!' % ' and '.join('**%s**' % x for x in lost) if len(lost) > 1 and not here else
                '👥 %s left the party or lost the connection, kupo!' % ' and '.join('**%s**' % x for x in lost))


# --- setup -------------------------------------------------------------------
def setup(cfg):
    print('\nBridge bot setup (kept in data\\bot_config.json on this PC only)\n')
    known = sorted(Game(DATA).statuses())
    print('Bot token: Discord Developer Portal > your app > Bot > Reset Token.')
    print('It stays hidden: paste it (right-click), then press Enter.%s' % (' Enter alone keeps the one you have.' if cfg['token'] else ''))
    while True:
        t = getpass.getpass('Bot token: ').strip()
        if re.fullmatch(r'[\w-]+\.[\w-]+\.[\w-]+', t):
            cfg['token'] = t
            print('Got it.')
        elif t:
            print("That doesn't look like a bot token (three parts with dots between). Try again.")
            continue
        break
    c = input('Channel for the cards, by name or link [%s]: ' % cfg['channel']).strip()
    if c:
        cfg['channel'] = c
    cur = cfg['characters'] or known
    c = input('Your characters on this PC, with commas, the main one first [%s]: ' % ', '.join(cur)).strip()
    cfg['characters'] = [x.strip().capitalize() for x in c.split(',') if x.strip()] if c else cur
    print("\nWho plays on this PC? He gets the alerts and may press the buttons. It takes his Discord user ID:\n"
          'Discord > Settings > Advanced > Developer Mode on, then right-click his name > Copy User ID.')
    was = [str(x) for x in cfg['alert_users']]
    while True:
        c = input("His ID (Enter: %s; 0 = the bot's owner): " % (', '.join(was) or "the bot's owner")).strip()
        if not c:
            break
        ids = [int(x) for x in re.findall(r'\d{15,21}', c)]
        if not ids and c != '0':
            print("That doesn't look like a user ID (17 to 19 digits). Try again.")
            continue
        # the one before loses his buttons with the alerts
        cfg['allowed_users'] = ids + [x for x in cfg['allowed_users'] if int(x) not in ids and str(x) not in was]
        cfg['alert_users'] = ids
        break
    save_json(CONFIG, cfg)
    print('\nSaved. "start_bot.bat setup" asks again.\n')


def load_config():
    cfg = dict(DEFAULTS)
    cfg.update(load_json(CONFIG, {}))
    if 'setup' in sys.argv[1:] or not cfg['token']:
        setup(cfg)
    if not cfg['token']:
        print('No token, no bot.')
        sys.exit(EXIT_SETUP)
    return cfg


# --- Discord -----------------------------------------------------------------
def make_bot(cfg, game):
    # the same rule as Bridge.lua's U.which
    MULES['here'] = (any(c.lower() == 'shadowhammer' for c in cfg['characters']) if cfg['characters'] else
                     os.path.isfile(os.path.join(game.data, 'status', 'Shadowhammer.json')))
    import discord

    buttons = (cfg.get('buttons') or BUTTONS)[:25]   # Discord's most
    if not any('edit' in b and not b['edit'] for b in buttons):
        buttons = buttons[:24]   # Command… still comes
    styles = {'green': discord.ButtonStyle.success, 'red': discord.ButtonStyle.danger, 'blue': discord.ButtonStyle.primary}
    none = discord.AllowedMentions.none()
    own = list(dict.fromkeys(cfg['characters'] + (cfg['farmers'] if cfg['characters'] else [])))   # the main one first

    def cut(s, n):
        return s if len(s) <= n else s[:n - 1] + '…'

    marks = {'mute': 0, 'plates': {}, 'mog': {}}   # what the card also shows
    gears = gear_review.Review(game.data)

    def card(name, s, now, pic=False, book=None):
        """The embeds of a card. A picture in the corner narrows every line of its embed, so with a
        portrait the name lines get an embed of their own and the rest keeps the full width."""
        s = s or {}
        on = bool(s) and age(s, now) <= FRESH
        dead = s.get('status') == 'dead'
        col = 0x747F8D if not on else 0xD83C3E if dead else 0x3BA55D
        e = discord.Embed(colour=col)
        e.set_footer(text=foot(s, on))
        if not s:
            e.description = '**%s**\nNot seen yet, kupo.' % name
            return [e]
        f = farm_info(s, now)
        head, says_how = headline(s, f, on, now, cfg)
        words, mins = head, ''
        if on and book is not None:
            mins = status_minutes(book, name, head, now)
            if cfg['fun_words']:
                words = fun_words(head, name, book[name]['since'], now)
        # bold, not a title or headings: Discord puts a gap after those. Then one empty line.
        top = ['**%s**' % x for x in (name, job_line(s), location(s, cfg), cut(words, 120) + mins) if x]
        top.append('Updated <t:%d:R>' % int(s.get('updated') or 0))   # only counts in a description, not in the footer
        cards = [e]
        if pic:
            h = discord.Embed(colour=col, description='\n'.join(top))
            h.set_thumbnail(url='attachment://portrait.png')
            cards, top = [h, e], []
        else:
            top.append('')
        act = s.get('activity') or {'engaged': 'fighting', 'idle': 'standing', 'event': 'talking', 'mount': 'riding', 'chocobo': 'riding'}.get(s.get('status'), str(s.get('status')))
        icon = {'fighting': '⚔️', 'dead': '💀', 'resting': '🏕️', 'riding': '🐤', 'talking': '💬', 'walking': '🚶'}.get(act, '🧍')
        if on:
            d = [] if says_how else ['%s **%s**' % (icon, first_up(act))]
            left = abyssea(s, now)
            if left is not None:
                d.append('🌀 Abyssea: **%d min** left (until <t:%d:t>)' % (left // 60, s['visitant_end']))
            v = '❤️ %s%%' % s.get('hpp')
            if s.get('max_mp'):
                v += '  🪄 %s%%' % s.get('mpp')
            d.append(v + '  ⚡ %s TP' % s.get('tp'))
            t = s.get('target')
            if t and act == 'fighting' and t.get('name') != name:
                d.append('🎯 %s, %s%%' % (t.get('name'), t.get('hpp')))
        else:
            d = []
        if on and marks['mute'] > now:
            d.insert(0, '🔕 Alerts are off until <t:%d:t>' % marks['mute'])
        if on and s.get('shutdown'):
            d.insert(0, '🌙 Shutting down: %s' % s['shutdown'])
        if on and pace(s):
            d.append(pace(s))
        if on and next_ml(s):
            d.append(next_ml(s))
        e.description = '\n'.join(top + d).strip() or None
        t, text = status_block(s, f, on, now)
        # the top says what is being done; here only how it goes
        t = re.sub(r'Status: (Farming (?!Domain Invasion))?', '', t)
        if text != 'Nothing is running.':
            if e.description:
                e.description += '\n\u200b'   # an empty line above the farm (Mark, 12-31)
            e.add_field(name=cut(t, 250), value=cut(text, 1000), inline=False)
        if not on:
            if not e.description and not e.fields:   # nothing left for the lower one: Discord refuses it empty
                cards = cards[:1]
                cards[0].set_footer(text=foot(s, on))
            return cards
        low = bags_party(s, cfg)   # then what has nothing to do with the farm
        mog = odyssey_line(s.get('moglophone'), marks['mog'].get(name), now)
        if name in marks['plates']:
            shiny, _, at, ruspix = marks['plates'][name]
            plate = '🔷 Sortie: %s' % ('**have it**' if shiny else '**ready**' if now >= at else '<t:%d:R>' % at)
            if ruspix:
                part, full, exact = ruspix
                plate += ' · 🟣 Ruspix: %s' % ('**full**' if part >= 1 else '%s%d%%, full <t:%d:R>' % ('' if exact else 'about ', part * 100, full))
            low += '\n' + plate   # right under the block
        if mog:
            low += '\n' + mog
        if s.get('vorseals'):
            low += '\n' + vorseal_line(s['vorseals'], s.get('dragons'))
        if domain_line(s.get('domain'), now):
            low += '\n' + domain_line(s['domain'], now)
        di = di_line(marks['di'].get(s.get('world')), now)
        if f and f['di'] and f['running']:   # the farm says the rest itself
            di = di_next(marks['di'].get(s.get('world')), now)
        if di:
            low += '\n' + di
        e.add_field(name='\u200b', value=low, inline=False)   # the empty name is the space above it
        return cards

    def cid(name, act):
        return 'bridge|%s|%s|%s' % (PC, name, act)

    # a button goes by its name, not its place: one of an old card can't do something else
    keys = []
    for b in buttons:
        k = plain(b['label'])[:30] or 'x'
        keys.append(k if k not in keys else '%s%d' % (k, len(keys)))

    def row(b, v, rows):
        """Its category's row while there is room, else the next with some (5 rows of 5)."""
        r = b['row'] if isinstance(b.get('row'), int) and 0 <= b['row'] <= 4 else max(rows, default=0)
        while rows[r] >= 5 and r < 4:
            r += 1
        rows[r] += 1
        return r

    def ko_buttons(name, v=None, rows=None):
        """v1.43.0 (Mark, 01-01 15:17: "a button ... to be used when you're dead ... accept raise / go home")."""
        v = v or discord.ui.View(timeout=None)
        for label, act in (('Accept raise', 'x:raise'), ('Go home', 'x:home')):
            v.add_item(discord.ui.Button(label=label, style=discord.ButtonStyle.danger, custom_id=cid(name, act), row=row({'row': 0}, v, rows) if rows is not None else None))
        return v

    def controls(name, dead=False):
        v, rows = discord.ui.View(timeout=None), Counter()
        if dead:   # the farm and fight buttons of the top row are no use then, and 25 is Discord's most
            ko_buttons(name, v, rows)
        for i, b in enumerate(buttons):
            if dead and (b.get('row') == 0 or len(v.children) >= 24):
                continue
            if name in b.get('not_on', ()) or b.get('only_on') and name not in b['only_on']:
                continue
            v.add_item(discord.ui.Button(label=b['label'][:80], style=styles.get(b.get('style'), discord.ButtonStyle.secondary),
                                         custom_id=cid(name, 'b:' + keys[i]), row=row(b, v, rows)))
        if not any('edit' in b and not b['edit'] for b in buttons):   # your own list without it
            v.add_item(discord.ui.Button(label='Command…', custom_id=cid(name, 'cmd'), row=min(4, max(rows, default=0) + (rows[max(rows, default=0)] >= 5))))
        return v

    class CommandBox(discord.ui.Modal):
        def __init__(self, bot, name, text='', card_of=None):
            super().__init__(title=cut('Command for ' + (PC if name == ALL else name), 45), timeout=600)
            self.bot, self.name, self.card_of = bot, name, card_of or name   # drop alerts belong to the card
            self.box = discord.ui.TextInput(label='Without the //', default=text or None, max_length=200,
                                            placeholder='aa farm Glavoid Shell 50')
            self.add_item(self.box)

        async def on_submit(self, it):
            self.bot.later(self.bot.tidy(it))
            try:
                await self.go(it)
            except discord.HTTPException as e:
                log.warning('box: %s', e)

        async def go(self, it):
            m = re.match(r'/*alert\b\s*(off\b)?\s*(.*)$', self.box.value.strip(), re.I)
            if m:
                await self.bot.drop_list(it, self.card_of, m.group(2).strip(), bool(m.group(1)))
                return
            await self.bot.run_commands(it, self.name, [game.typed(self.box.value)])

    class SendBox(discord.ui.Modal):
        def __init__(self, bot, name, to):
            super().__init__(title='Send to', timeout=600)
            self.bot, self.name = bot, name
            self.box = discord.ui.TextInput(label='Character', default=to or None, max_length=15)
            self.count = discord.ui.TextInput(label='Send once there are at least', default='1', max_length=3)
            self.add_item(self.box)
            self.add_item(self.count)

        async def on_submit(self, it):
            self.bot.later(self.bot.tidy(it))
            to, n = self.box.value.strip(), self.count.value.strip()
            if not re.fullmatch(r'[A-Za-z]{3,15}', to) or not n.isdigit() or not int(n):
                await it.response.send_message('It needs a character name and a number, kupo.', ephemeral=True)
                return
            await self.bot.bag_apply(it, self.name, 'send', to, int(n))

    class TellBox(discord.ui.Modal):
        def __init__(self, bot, name, to):
            super().__init__(title=cut('%s: tell to %s' % (name, to), 45), timeout=600)
            self.bot, self.name, self.to = bot, name, to
            self.box = discord.ui.TextInput(label='Message', max_length=120)
            self.add_item(self.box)

        async def on_submit(self, it):
            self.bot.later(self.bot.tidy(it))
            try:
                await self.go(it)
            except discord.HTTPException as e:
                log.warning('box: %s', e)

        async def go(self, it):
            await self.bot.run_commands(it, self.name, ['input /tell %s %s' % (self.to, self.box.value.strip())], targets_too=True)

    class Bot(discord.Client):
        def __init__(self):
            super().__init__(intents=discord.Intents(guilds=True), allowed_mentions=none)
            self.state = {'cards': {}, 'farms': {}}
            try:
                self.state.update(load_json(STATE, {}))
            except ValueError:
                pass
            self.friends_on, self.doing_saved = [], 0
            self.watch, self.owners, self.shown = Watcher(cfg['alerts_off'], cfg['low']), set(), {}
            self.chan, self.said, self.next_cards, self.next_plates = None, None, 0, 0
            marks['mute'] = self.state.get('mute_until') or 0
            marks['di'] = self.state.setdefault('di', {})
            self.di_t, self.di_off = 0, False
            self.learning = asyncio.Lock()
            self.card_chans, self.friends_all = set(), 0
            self.gear_bad = {}
            self.after = None   # the farm that starts again after an update
            self.ledger, self.next_save = Ledger(self.state), 0
            self.restart = self.updating = False
            self.up, self.picks, self.tries, self.camera = {}, {}, {}, asyncio.Lock()
            self.on, self.shoot, self.last_on, self.fails, self.no_window = {}, set(), None, {}, 0
            self.since, self.extra, self.junks, self.answers, self.versions = {}, None, {}, {}, None
            self.mtime = os.path.getmtime(__file__)
            self.exit_code = 0

        async def setup_hook(self):
            app = await self.application_info()
            self.owners = {m.id for m in app.team.members} if app.team else {app.owner.id}
            self.invite = discord.utils.oauth_url(app.id, scopes=('bot',), permissions=discord.Permissions(
                view_channel=True, send_messages=True, embed_links=True, read_message_history=True))
            self.job = asyncio.create_task(self.loop_())
            self.ear = asyncio.create_task(self.asked_())

        def tell(self, s):   # the console, once per change
            if s != self.said:
                self.said = s
                log.info(s)

        def allowed(self, uid):
            return (cfg['owner_allowed'] and uid in self.owners) or uid in {int(x) for x in cfg['allowed_users']}

        def find_channel(self):
            want = str(cfg['channel']).strip()
            ids = re.findall(r'\d{15,}', want)
            chans = [c for g in self.guilds for c in g.text_channels]
            c = next((c for c in chans if (c.id == int(ids[-1]) if ids else c.name == want.lstrip('#').lower())), None)
            if not c and self.state.get('channel'):   # renamed: the one the cards are in
                c = next((x for x in chans if x.id == self.state['channel']), None)
            if not self.guilds:
                self.tell('The bot is in no server yet. Open this link to add it:\n  ' + self.invite)
            elif not c:
                self.tell('No channel "%s" that the bot can see in: %s. Create it, or let the bot see it.' % (want, ', '.join(g.name for g in self.guilds)))
            else:
                p = c.permissions_for(c.guild.me)
                if not (p.view_channel and p.send_messages and p.embed_links and p.read_message_history):
                    self.tell('In #%s the bot needs View Channel, Send Messages, Embed Links and Read Message History.' % c.name)
                    return None
                self.tell('Showing cards in #%s on %s.' % (c.name, c.guild.name))
            return c

        async def asked_(self):
            """Bridge holds a /logout for a character without a portrait and asks for it here."""
            p, old = os.path.join(game.data, 'portrait_ask.txt'), None
            while not self.is_closed():
                try:
                    with open(p, encoding='ascii', errors='replace') as f:
                        l = f.read().strip()
                except OSError:
                    l = ''
                m = re.fullmatch(r'(\d+)\|([A-Za-z]+)\|([A-Z]+)', l)
                if m and l != old and abs(time.time() - int(m.group(1))) < 6 and not self.camera.locked():
                    self.shoot_now(m.group(2), m.group(3))
                old = l
                await asyncio.sleep(0.3)

        def later(self, job):
            t = asyncio.create_task(job)
            self.shoot.add(t)   # keeps it alive until it is done
            t.add_done_callback(self.shoot.discard)

        def shoot_now(self, n, job):
            self.later(self.auto_portrait(n, job, self.fails.get((n, job), 0) >= 2))

        def beat(self, now):
            """Tells Bridge that the bot takes portraits, and for whom it has given up."""
            if cfg['auto_portrait'] and PIL_OK and now >= self.no_window:
                try:
                    with open(os.path.join(game.data, 'portrait_bot.txt'), 'w') as f:
                        f.write('%d\n' % now + ''.join('%s|%s\n' % k for k, v in self.fails.items() if v >= 6))
                except OSError:
                    pass

        async def loop_(self):
            await self.wait_until_ready()
            while not self.is_closed():
                try:
                    await self.tick(time.time())
                except (discord.HTTPException, OSError, asyncio.TimeoutError) as e:
                    log.warning('%s: %s', type(e).__name__, e)
                except Exception:
                    log.exception('tick')
                try:   # v1.16.0
                    await self.learn(time.time())
                except (discord.HTTPException, OSError, asyncio.TimeoutError) as e:
                    log.warning('AA learnings: %s: %s', type(e).__name__, e)
                except Exception:
                    log.exception('learn')
                try:   # v1.29.0
                    await self.share_di(time.time())
                except (discord.HTTPException, OSError, asyncio.TimeoutError) as e:
                    if not self.di_off:   # said once, not every minute
                        log.warning('Domain Invasion news: %s: %s', type(e).__name__, e)
                    self.di_off, self.di_t = True, time.time() + 300
                except Exception:
                    log.exception('share_di')
                    self.di_t = time.time() + 300
                if self.restart or not self.updating and self.updated():
                    log.info('Restarting%s.', '' if self.restart else ': bridge_bot.py was updated')
                    self.exit_code = EXIT_RESTART
                    await self.close()
                    return
                await asyncio.sleep(5)

        def updated(self):
            try:
                m = os.path.getmtime(__file__)
                if m == self.mtime or time.time() - m < 5:
                    return False
                with open(__file__, 'rb') as f:
                    compile(f.read(), __file__, 'exec')
                return True
            except (OSError, SyntaxError, ValueError):
                return False

        def learn_chan(self):
            want = str(cfg.get('learn_channel') or '').strip()
            if not want:
                return None
            ids = re.findall(r'\d{15,}', want)
            chans = [c for g in self.guilds for c in g.text_channels]
            return next((c for c in chans if (c.id == int(ids[-1]) if ids else c.name == want.lstrip('#').lower())), None)

        async def share_di(self, now):
            """v1.29.0: the newest word on the Domain Invasion, from and to every PC."""
            known, news = self.state['di'], []
            for s in game.statuses().values():
                d, w = s.get('di'), s.get('world')
                if d and w and d.get('boss') in DRAGONS and d.get('stage') in DI_SAYS and -60 < now - d['at'] < 1800:
                    d = {'boss': d['boss'], 'stage': d['stage'], 'at': int(d['at']), 'spot': d.get('spot'), 'world': re.sub(r'\W', '', str(w))}
                    if di_new(d, known.get(d['world'])):
                        news.append(d)
            if now < self.di_t and not (news and not self.di_off):
                return
            self.di_t = now + 60
            ch = self.learn_chan() if cfg['share_di'] else None
            if ch and news:   # two PCs hear the same line at once: not both in the same moment
                await asyncio.sleep(zlib.crc32(PC.encode()) % 40 / 10)
            seen, before = set(), dict(known)
            if ch:
                async for m in ch.history(limit=30):   # newest first
                    d = di_read(m.content) if m.author.id == self.user.id else None
                    if d and d['world'] not in seen:
                        seen.add(d['world'])
                        if di_new(d, known.get(d['world'])):
                            known[d['world']] = d
            for d in sorted(news, key=lambda d: d['at']):
                if not di_new(d, known.get(d['world'])):
                    continue   # another PC was first
                if ch:
                    await ch.send(di_post(d), silent=True)
                known[d['world']] = d   # only now: a post that failed is tried again
            self.di_off = False
            if known != before:
                self.next_cards = 0
                save_json(STATE, self.state)

        def keeper(self):
            return PC.lower() == str(cfg['learn_keeper']).lower()

        async def learn(self, now, asked=False):
            if asked or now >= self.state.get('learn_t', 0):
                async with self.learning:   # the button and the clock: one at a time
                    return await self.learn_now(now, asked)

        async def fetch_logs(self):
            """The release PC, after Send logs now on another PC's card: looks every 4 s until they came (2 min)."""
            for _ in range(30):
                await asyncio.sleep(4)
                try:
                    if await self.learn(time.time(), True):
                        return
                except (discord.HTTPException, OSError, asyncio.TimeoutError) as e:
                    log.warning('Send logs now: %s: %s', type(e).__name__, e)

        async def send_logs(self, it, name):
            """v1.40.0 (Mark, 01-01 13:36: "if there's an issue that we need to get research right now from one of the
            other clients"): this PC's AutoAttack logs that were not sent yet, at once."""
            await it.response.defer(ephemeral=True, thinking=True)
            log.info('%s (%s) -> %s: send logs now', it.user, it.user.id, name)
            who = cfg['nicknames'].get(name, name)
            where = '`autoattack\\data\\sync\\logs\\`'
            folder = os.path.join(game.data, '..', '..', 'autoattack', 'data', 'logs')
            have = sorted((m.group(2), m.group(1)) for m in map(LOG_FILE.fullmatch, os.listdir(folder) if os.path.isdir(folder) else ()) if m and m.group(1) != 'NoChar')
            if not cfg['share_logs']:
                text = "Sending logs is turned off on this PC (`share_logs` in its bot_config.json), kupo."
            elif not have:
                text = '**%s**\'s PC has no AutoAttack logs, kupo. It needs AutoAttack 9.98 or newer: press Update Addons.' % who
            elif not self.keeper() and not self.learn_chan():
                text = "I can't find the #%s channel, kupo." % cfg['learn_channel']
            else:
                text = None
            if text:
                await it.edit_original_response(content=text)
                return
            try:
                r = await self.learn(time.time(), True)
            except (discord.HTTPException, OSError, asyncio.TimeoutError) as e:
                log.warning('Send logs now: %s: %s', type(e).__name__, e)
                await it.edit_original_response(content='⚠️ The logs could not be sent, kupo: %s. Try it again in a minute.' % type(e).__name__)
                return
            day = time.strftime('%Y-%m-%d')
            mine = [d for d, c in have if c == name]
            file = 'For Claude: `%s\\aa_%s_%s_%s.log` in %s' % (name, name, mine[-1], PC, where) if mine else 'They are in %s' % where
            if mine and mine[-1] != day:
                file += '\n-# %s\'s newest log is from %s.' % (who, mine[-1])
            if self.keeper():
                await it.edit_original_response(content='✅ This is the PC that keeps the logs, and they are up to date now, kupo!\n' + file)
                return
            if not r:
                sent = self.state.get('logs_sent')
                await it.edit_original_response(content='✅ Nothing new since the last time%s, kupo: everything was sent already.\n%s' % (' (<t:%d:t>)' % sent if sent else '', file))
                return
            text = '📤 **%s**\'s logs up to now are sent (%d KB), kupo!' % (who, r['kb'])
            await it.edit_original_response(content=text + ' Waiting for %s to fetch them…' % cfg['learn_keeper'])
            t0 = time.time()
            while time.time() < t0 + 120:
                await asyncio.sleep(4)
                try:
                    m = await r['post'].channel.fetch_message(r['post'].id)
                except discord.HTTPException:
                    continue
                if LOGS_THERE in m.content:
                    await it.edit_original_response(content='✅ **%s**\'s logs up to now are on **%s** (%d KB), ready for Claude, kupo!\n%s' % (who, cfg['learn_keeper'], r['kb'], file))
                    return
            await it.edit_original_response(content=text + '\n⚠️ %s has not fetched them yet. Its bot does that by itself when it runs.\n%s' % (cfg['learn_keeper'], file))

        async def learn_now(self, now, asked):
            """v1.16.0: AutoAttack's learning: posted from a friend's PC, taken in on the release PC. asked: Send
            logs now. Gives what came of that: {post, kb} on a friend's PC, True when asked-for logs came here."""
            aa = os.path.normpath(os.path.join(game.data, '..', '..', 'autoattack', 'data'))
            sync = cfg.get('learn_sync_dir') or os.path.join(aa, 'sync')
            collect = self.keeper()
            self.state['learn_t'] = now + LOG_EVERY
            logs = os.path.join(sync, 'logs')
            log_dir = os.path.join(aa, 'logs')
            if collect:
                n = await asyncio.to_thread(from_onedrive, LEARN_OLD, sync)
                if n:
                    log.info('AA learnings: %d newer file(s) brought over from OneDrive into %s.', n, sync)
            if collect and cfg['share_logs'] and (asked or now > self.state.get('logs_own', 0) + LEARN_EVERY - 60):   # this PC's own logs go in the same place
                self.state['logs_own'] = now
                mine, upto = await asyncio.to_thread(log_parts, log_dir, self.state.get('logs'), now)
                await asyncio.to_thread(keep_logs, logs, PC, mine)
                self.state['logs'] = upto
                await asyncio.to_thread(old_logs, logs, now)
                save_json(STATE, self.state)
            addons = os.path.normpath(os.path.join(game.data, '..', '..'))
            if collect and cfg['share_configs']:
                for p, n in own_configs(addons):
                    with open(p, 'rb') as f:
                        await asyncio.to_thread(keep_config, sync, PC, n, f.read())
            ch = self.learn_chan()
            if not ch:
                return
            if collect:
                after = self.state.get('learn_after')
                got, came = 0, False
                new_logs = []
                async for m in ch.history(limit=200, after=discord.Object(after) if after else None, oldest_first=True):
                    if not m.content.startswith('AA learnings from ') or m.content.startswith('AA learnings from %s ' % PC):
                        self.state['learn_after'] = m.id
                        continue
                    for a in m.attachments:
                        if not (a.filename.endswith('.zip') and a.size < 8 * 1024 * 1024):
                            continue
                        try:
                            z = zipfile.ZipFile(io.BytesIO(await a.read()))
                        except (zipfile.BadZipFile, discord.HTTPException):
                            continue
                        for zi in z.infolist():
                            n = os.path.basename(zi.filename)
                            nmp = NM_PART.fullmatch(n)   # v1.42.0
                            if nmp:
                                if zi.file_size <= 2 * 1024 * 1024:
                                    await asyncio.to_thread(keep_nm, os.path.join(sync, 'nm_log'), nmp.group(1), nmp.group(2), int(nmp.group(3)), z.read(zi))
                                    got += 1
                                continue
                            part = LOG_PART.fullmatch(n)
                            if part:
                                if zi.file_size <= LOG_MOST:
                                    await asyncio.to_thread(keep_logs, logs, part.group(1), [(part.group(2), part.group(3), int(part.group(4)), z.read(zi))])
                                    new_logs.append(part.group(2))
                                continue
                            conf = CONF.fullmatch(n)
                            if conf and zi.file_size <= 2 * 1024 * 1024:
                                if await asyncio.to_thread(keep_config, sync, conf.group(1), conf.group(2), z.read(zi)):
                                    log.info('Settings to review: %s of %s.', conf.group(2), conf.group(1))
                                continue
                            if not LEARN_OK.match(n) or zi.file_size > 2 * 1024 * 1024:
                                continue
                            d = os.path.join(sync, 'nm_log') if n.startswith('nmlog_') else sync
                            os.makedirs(d, exist_ok=True)
                            with open(os.path.join(d, n), 'wb') as f:
                                f.write(z.read(zi))
                            got += 1
                    self.state['learn_after'] = m.id   # only now: a post that could not be saved is read again
                    if LOGS_ASKED in m.content and LOGS_THERE not in m.content:
                        came = True
                        try:
                            await m.edit(content=m.content + LOGS_THERE + PC)   # the other PC waits for this
                        except discord.HTTPException as e:
                            log.warning('Send logs now: %s', e)
                save_json(STATE, self.state)
                if got:
                    log.info('AA learnings: %d file(s) from other PCs into %s.', got, sync)
                if new_logs:
                    log.info('AA logs: %d new part(s) from other PCs (%s).', len(new_logs), ', '.join(sorted(set(new_logs))))
                return came
            # a friend's PC: what changed goes out
            files = []
            sd = os.path.join(aa, 'sync')
            for n in (os.listdir(sd) if os.path.isdir(sd) else ()):
                if LEARN_OK.match(n):
                    files.append((os.path.join(sd, n), n))
            ld = os.path.join(aa, 'nm_log')
            nm_parts, nm_upto = [], {}   # v1.42.0: only what the NM logs gained
            nm_full = now > self.state.get('nm_full', 0) + LEARN_FULL
            nm_sent = {} if nm_full else dict(self.state.get('nm_sent') or {})
            for n in (os.listdir(ld) if os.path.isdir(ld) else ()):
                mz = re.fullmatch(r'(\d+)\.txt', n)
                if mz:
                    pth = os.path.join(ld, n)
                    size = os.path.getsize(pth)
                    at = nm_sent.get(n, 0)
                    if size < at:
                        at = 0
                    if size > at:
                        try:
                            with open(pth, 'rb') as f:
                                f.seek(at)
                                chunk = f.read(min(size - at, 2 * 1024 * 1024))
                        except OSError:
                            continue
                        nm_parts.append((mz.group(1), at, chunk))
                        nm_upto[n] = at + len(chunk)
            if cfg['share_configs']:
                files += [(p, 'conf_%s_%s' % (PC, n)) for p, n in own_configs(addons)]
            sig = ';'.join('%s:%d:%d' % (n, os.path.getsize(p), os.path.getmtime(p)) for p, n in sorted(files, key=lambda x: x[1]))
            # v1.41.0 (Mark, 01-01 15:12: "make sure we're being efficient about all the files we're sending"): one new NPC
            # sent every zone's files (about 190) each hour -- now only the files whose size / time changed since they
            # last went out; every file once a day
            fsig = {n: '%d:%d' % (os.path.getsize(p), os.path.getmtime(p)) for p, n in files}
            full = now > self.state.get('learn_full', 0) + LEARN_FULL
            sent_f = self.state.get('learn_files') or {}
            if sig == self.state.get('learn_sig') or not asked and now < self.state.get('learn_sent', 0) + LEARN_EVERY - 60:
                files = []   # nothing new, or sent within the hour
            elif not full:
                files = [(p, n) for p, n in files if sent_f.get(n) != fsig[n]]
            if not asked and now < self.state.get('learn_sent', 0) + LEARN_EVERY - 60:
                nm_parts = []   # v1.42.0: NM log parts go with the hourly learning
            # v1.39.0: the logs, only what is new in them
            parts, upto = await asyncio.to_thread(log_parts, log_dir, self.state.get('logs', {} if asked else None), now) if cfg['share_logs'] else ([], {})
            if not asked and not files and sum(len(x[3]) for x in parts) < LOG_LITTLE and now < self.state.get('logs_sent', 0) + LEARN_EVERY - 60:
                parts = []
            if not files and not parts and not nm_parts or asked and not parts:
                return
            b = io.BytesIO()
            with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
                for p, n in files:
                    if os.path.getsize(p) <= 2 * 1024 * 1024:
                        z.write(p, n)
                for char, date, start, text in parts:
                    z.writestr('aalog_%s_%s_%s_%d.log' % (PC, char, date, start), text)
                for zone, start, chunk in nm_parts:   # v1.42.0
                    z.writestr('nmpart_%s_%s_%d.txt' % (PC, zone, start), chunk)
            if b.tell() > 8 * 1024 * 1024:
                log.warning('AA learnings: %d KB is too big for one post.', b.tell() // 1024)
                return
            size = b.tell()
            b.seek(0)
            who = ', '.join(cfg['characters']) or 'this PC'
            count = len(files) + len(parts) + len(nm_parts)
            post = await ch.send('AA learnings from %s (%s): %d file%s%s%s.' % (PC, who, count, '' if count == 1 else 's', ', logs too' if parts else '', LOGS_ASKED if asked else ''),
                          file=discord.File(b, 'aa-learnings-%s-%s.zip' % (PC, time.strftime('%Y%m%d-%H%M'))), silent=True)
            if nm_parts:   # v1.42.0
                self.state['nm_sent'] = dict(nm_sent, **nm_upto)
                if nm_full:
                    self.state['nm_full'] = now
                self.state['learn_sent'] = now
            if files:
                self.state['learn_sig'], self.state['learn_sent'] = sig, now
                sent_f = dict(self.state.get('learn_files') or {})   # v1.41.0: what went out, file by file
                for p, n in files:
                    sent_f[n] = fsig.get(n)
                self.state['learn_files'] = sent_f
                if full:
                    self.state['learn_full'] = now
            if parts:   # only now: a post that failed goes out again next time
                self.state['logs'], self.state['logs_sent'] = upto, now
            save_json(STATE, self.state)
            log.info('AA learnings: %d file(s) posted to #%s (%d KB).', count, ch.name, (size + 1023) // 1024)
            return {'post': post, 'kb': (size + 1023) // 1024}

        async def tick(self, now):
            st = game.statuses()
            for n, s in st.items():
                f, a = farm_info(s, now), s.get('aa') or {}
                farm = None
                if f and f['running'] and f['age'] < 90:
                    farm = f['farm']
                elif a.get('mode') == 'farm' and a.get('what') and age(s, now) <= FRESH:
                    farm = a['what']
                if farm and self.state['farms'].get(n) != farm:
                    self.state['farms'][n] = farm
                    save_json(STATE, self.state)
            here = {s.get('version') for s in st.values() if age(s, now) <= FRESH}, [installed(a, d) for a, d, _, _ in tracked()]
            if now - NEWEST['at'] > 120 or here != self.versions:   # at once when something was updated here
                NEWEST['at'], self.versions = now, here
                self.looking = asyncio.create_task(asyncio.to_thread(look_newest))
            keep = min(14, float(cfg['clear_minutes'] or 0)) * 60   # Discord allows it for 15 min
            for uid, (it, at) in list(self.answers.items()):
                if keep and time.time() - at > keep:
                    del self.answers[uid]
                    await self.erase(it)
            # the names are only needed while something lies in the pool of a farm
            need = any(s.get('pool') and s.get('aa_farm') and age(s, now) <= FRESH for s in st.values())
            watch_pops(st, now, await asyncio.to_thread(game.item_names) if need else game.items or {})
            if Cutter.run and now - Cutter.used > 600 and not self.camera.locked():   # the picture models: only while pictures are made
                Cutter.run = Face.run = None
            await self.keep_books(st, now)
            await self.messages(st)
            self.maybe_portrait(st, now)
            if cfg['alerts']:
                for text in self.watch.step(st, own, now):
                    await self.alert(text, view=self.stock_up(text.who) if text.kind == 'low' else self.one_button(text.who, 'unstick') if text.kind == 'menu' else ko_buttons(text.who) if text.kind == 'dead' else None, kind=text.kind)
            if now >= self.next_plates:
                self.next_plates = now + 60
                await self.sortie(now)
                await self.gear_watch(st, now)
                await self.vorseal_watch(st, now)
            if now < self.next_cards:
                return
            self.next_cards = now + max(10, int(cfg['card_seconds']))
            self.chan = self.find_channel()
            if not self.chan:
                return
            if self.state.get('channel') != self.chan.id:
                self.state['channel'], self.state['cards'] = self.chan.id, {}
            # one card for this PC: whoever is logged in. A second one only for a second game window.
            top, extra = self.on_top(st, now)
            slot = own[0] if own else 'pc'
            for n in [x for x in (top, extra) if x]:
                MEMORY[n] = await asyncio.to_thread(game_memory, n)
            MEMORY['addons'] = await asyncio.to_thread(addon_memory, now) if top and not extra else {}   # the log doesn't say whose
            if top:
                await self.show(slot, top, st.get(top), now)
            if extra:
                await self.show('*', extra, st[extra], now)
            for k in [k for k in self.state['cards'] if k != slot and not (k == '*' and extra)]:
                await self.drop(k)

        def on_top(self, st, now):
            """(who the PC's card shows, who is on in a second window or None)."""
            live = [n for n, s in st.items() if age(s, now) <= 12]   # Bridge writes every 5 s
            self.since = {n: self.since.get(n, st[n]['updated']) for n in live}
            main, last = own[0] if own else None, self.last_on
            quiet = age(st[last], now) if last in st else 1e9
            new = [n for n in live if n != last and self.since[n] > now - quiet]
            if main in live:
                top = main
            elif last in live or quiet <= FRESH and not new:   # there, or only changing zones
                top = last
            elif live:
                top = max(new or live, key=lambda n: st[n]['updated'])
            elif quiet <= 300:   # between two characters
                top = last
            else:
                top = main or max(st, key=lambda n: st[n]['updated'], default=None)
            more = [n for n in live if n != top] or [n for n in (self.extra,) if n in st and n != top and n != last and age(st[n], now) <= FRESH]
            self.last_on, self.extra = top, max(more, key=lambda n: st[n]['updated'], default=None)
            return top, self.extra

        async def keep_books(self, st, now):
            for n in own:
                if n in st and age(st[n], now) <= FRESH:
                    self.ledger.see(n, st[n], farm_info(st[n], now), now)
            if self.ledger.dirty and now >= self.next_save:
                self.next_save, self.ledger.dirty = now + 60, False
                save_json(STATE, self.state)
            m = re.fullmatch(r'(\d\d?):(\d\d)', str(cfg['summary'] or ''))
            t = time.localtime(now)
            if m and 0 <= t.tm_hour * 60 + t.tm_min - int(m.group(1)) * 60 - int(m.group(2)) < 240:
                day = time.strftime('%Y-%m-%d', t)
                if self.state.get('summary_day') != day:
                    self.state['summary_day'] = day
                    save_json(STATE, self.state)
                    text = self.ledger.summary(own, now)
                    if text:
                        pics = []
                        try:
                            for i, n in enumerate(own[:4]):
                                rows = self.ledger.night(n, now)
                                if rows:
                                    pics.append(('night%d.png' % i, png(night_chart(n, rows)).getvalue()))
                        except ImportError:
                            pass
                        await self.alert(text[:1900], pics=pics)

        async def show(self, slot, name, s, now):
            pic = self.pic(name, s)
            stamp = (pic, os.path.getmtime(pic)) if pic else None
            e = card(name, s, now, bool(pic), self.state.setdefault('doing', {}))
            if now - self.doing_saved > 60:
                self.doing_saved = now
                save_json(STATE, self.state)
            dead = bool(s) and s.get('status') == 'dead' and age(s, now) <= FRESH
            d = [x.to_dict() for x in e], stamp, dead
            # the picture goes up only when it is new; an edit without it keeps the one there
            files = {} if slot in self.up and self.up[slot] == stamp else {'attachments': [discord.File(pic, 'portrait.png')] if pic else []}
            mid = self.state['cards'].get(slot)
            if mid and self.shown.get(slot) == d:
                return
            if mid:
                try:
                    await self.chan.get_partial_message(mid).edit(embeds=e, view=controls(name, dead), **files)
                    self.shown[slot], self.up[slot] = d, stamp
                    return
                except discord.NotFound:
                    pass
            m = await self.chan.send(embeds=e, view=controls(name, dead), silent=True, files=[discord.File(pic, 'portrait.png')] if pic else [])
            self.state['cards'][slot], self.shown[slot], self.up[slot] = m.id, d, stamp
            save_json(STATE, self.state)

        async def drop(self, slot):
            mid = self.state['cards'].pop(slot)
            self.shown.pop(slot, None)
            save_json(STATE, self.state)
            try:
                await self.chan.get_partial_message(mid).delete()
            except discord.NotFound:
                pass

        def targets(self):   # who gets the alerts
            return {int(x) for x in cfg['alert_users']} or (self.owners if cfg['owner_allowed'] else set())

        async def sortie(self, now):
            """A new Sortie plate can be picked up, or Ruspix's plate is full: each said once for each entry."""
            marks['plates'] = await asyncio.to_thread(game.plates)
            marks['mog'] = await asyncio.to_thread(game.moglophones, own)
            said, st = self.state.setdefault('moglophone', {}), None
            for n, (has, at, _) in marks['mog'].items():
                if said.get(n) == at or now < at or now < marks['mute']:
                    continue
                said[n] = at
                save_json(STATE, self.state)
                st = st if st is not None else game.statuses()
                if not has and not (st.get(n) or {}).get('moglophone') and now - at < 43200 and cfg['alerts'] and 'plate' not in cfg['alerts_off']:
                    await self.alert("🎶 **%s**'s next Moglophone is ready, at the Pilgrim Moogle in Rabao, kupo!" % n, kind='plate')
            told, full = self.state.setdefault('plates', {}), self.state.setdefault('ruspix', {})
            for n, (_, entered, _, ruspix) in marks['plates'].items():
                if not ruspix or ruspix[0] < 1 or full.get(n) == entered or now < marks['mute']:
                    continue
                full[n] = entered
                save_json(STATE, self.state)
                if now - ruspix[1] < 43200 and cfg['alerts'] and 'plate' not in cfg['alerts_off']:
                    await self.alert("🟣 **%s**'s Ruspix's plate is full! Trade it to Ruspix in Leafallia for an extra Sortie, kupo!" % n, kind='plate')
            for n, (shiny, entered, at, _) in marks['plates'].items():
                if not entered or told.get(n) == entered or now < at or now < marks['mute']:
                    continue
                told[n] = entered
                save_json(STATE, self.state)
                if not shiny and now - at < 43200 and cfg['alerts'] and 'plate' not in cfg['alerts_off']:
                    await self.alert("🔷 **%s**'s Sortie plate is ready, at the Diaphanous Transposer, kupo!" % n, kind='plate')

        def stock_up(self, name):
            return self.one_button(name, 'stockup')

        def one_button(self, name, what):
            i = next((i for i, b in enumerate(buttons) if what in (b.get('farm'), b.get('show'))), None)
            if i is None:
                return None
            v = discord.ui.View(timeout=None)
            v.add_item(discord.ui.Button(label=buttons[i]['label'], style=discord.ButtonStyle.primary, custom_id=cid(name, 'b:' + keys[i])))
            return v

        async def ko(self, it, name, what):
            """Accept raise / Go home: for the dead only, so an old alert can't send anybody home."""
            s = game.statuses().get(name) or {}
            why = self.offline(name)
            if not why and s.get('status') != 'dead':
                why = '**%s** is not dead (any more), kupo. Nothing was sent.' % name
            v = (s.get('addons') or {}).get('AutoAttack')
            if not why and (not v or ver_key(v) < ver_key('10.10')):
                why = '**%s** needs AutoAttack 10.10 for this, kupo (%s). Press Update Addons once the character is up again.' % (name, 'it has ' + str(v) if v else "it isn't loaded")
            if why:
                await it.response.send_message(why, ephemeral=True)
                return
            await self.run_commands(it, name, ['aa ko ' + what], targets_too=True)

        async def unstick(self, it, name, i, yes):
            """The character hangs in a menu that isn't there: AutoAttack closes it (aa nav unstick)."""
            why = self.offline(name)
            if why:
                await it.response.send_message(why, ephemeral=True)
                return
            was = (game.statuses().get(name) or {}).get('status')
            if was != 'event' and not yes:
                v = discord.ui.View(timeout=None)
                v.add_item(discord.ui.Button(label='Do it anyway', style=discord.ButtonStyle.secondary, custom_id=cid(name, 'y:' + keys[i])))
                await it.response.send_message("**%s** isn't in a menu right now (%s), kupo. This only helps when a menu hangs, and it stops a warp that is under way." % (name, was or 'unknown'), view=v, ephemeral=True)
                return
            await it.response.defer(ephemeral=True, thinking=True)
            log.info('%s (%s) -> %s: aa nav unstick', it.user, it.user.id, name)
            t0 = time.time()
            game.send(name, ['aa nav unstick'])
            now_ = was
            while time.time() < t0 + 20:
                await asyncio.sleep(1)
                s = game.statuses().get(name) or {}
                now_ = s.get('status')
                if (s.get('updated') or 0) > t0 + 2 and now_ != 'event':
                    break
            if now_ == 'event':
                text = '⚠️ **%s** is still in the menu, kupo. Try it once more; if that doesn\'t help, changing the zone or logging out does.' % name
            elif was == 'event':
                text = '✅ **%s** is out of the menu and can move again, kupo!' % name
            else:
                text = '✅ Sent to **%s**, kupo.' % name
            await it.edit_original_response(content=text)

        async def vorseals(self, it, name, pick=None):
            """The Vorseals page; with pick the missions, quests, titles and NMs one of them still needs."""
            s = game.statuses().get(name) or {}
            v = s.get('vorseals')
            view, title = discord.ui.View(timeout=None), '%s: vorseals' % name
            text = vorseal_text(v, s.get('dragons'))
            if v and v.get('tiers'):
                log_ = await asyncio.to_thread(vorseals.quest_log, os.path.normpath(os.path.join(game.data, '..', '..')), name)
                up = vorseal_up(v)[0]
                left = {k: vorseals.still_open(k, up.get(k), log_, v.get('nm') or {}) for k in VORSEALS if k in vorseals.NMS and up.get(k, 0) < VR_MAX[k]}
                if left:
                    sel = discord.ui.Select(custom_id=cid(name, 'v:pick'), placeholder='What unlocks more of…', row=0)
                    for k, r in left.items():
                        l = r['open'] + r['maybe']
                        deeds, nms = sum(x[0] == 'deed' for x in l), sum(x[0] != 'deed' for x in l)
                        what = [n for n in (('%d missions/quests/titles' % deeds if deeds > 1 else '1 mission/quest/title') if deeds else '', '%d NM%s' % (nms, '' if nms == 1 else 's') if nms else '') if n]
                        sel.add_option(label='%s: %d more' % (VORSEALS[k][0], VR_MAX[k] - up.get(k, 0)), value=k, description=' · '.join(what)[:100] or None, default=k == pick)
                    view.add_item(sel)
                if pick in left:
                    title = '%s: %s, %d of %d unlocked' % (name, VORSEALS[pick][0], up.get(pick, 0), VR_MAX[pick])
                    text = vorseals.text(left[pick])
                    if not log_:
                        text = 'No quest log of %s yet: FindAll writes it in the game (`//find quest`).\n\n' % name + text
                    if '289' not in (v.get('nm') or {}) and any(x[0] == vorseals.RU for x in left[pick]['maybe']):
                        text += "\n\n-# The book in Escha - Ru'Aun hasn't been read yet. Stand next to it once: it can settle some of these."
                    text += '\n\n-# From BG Wiki, your quest log and the Register of Deeds. Each one is good for one tier.'
                    view.add_item(discord.ui.Button(label='◀ All vorseals', style=discord.ButtonStyle.secondary, custom_id=cid(name, 'v:all'), row=1))
            e = discord.Embed(title=title, colour=0x5865F2, description=cut(text, 4000))
            if pick is None:
                await it.response.send_message(embed=e, view=view, ephemeral=True)
            else:
                await it.response.edit_message(embed=e, view=view)

        async def vorseal_watch(self, st, now):
            """A vorseal tier is unlocked and not bought: said once for each tier."""
            told = self.state.setdefault('vorseals', {})
            for n in own:
                x = st.get(n) or {}
                if not (x.get('vorseals') or {}).get('tiers') or age(x, now) > FRESH or now < marks['mute']:
                    continue
                v = with_dragons(x['vorseals'], x.get('dragons'))
                mine = told.setdefault(n, {})
                todo = [(k, have, up) for k, have, up in vorseal_todo(v) if up > mine.get(k, 0)]
                total = (v.get('up') or {}).get('all') or 0
                more = vorseal_up(v)[1] or 0
                more = more if more and total > mine.get('all', 0) else 0
                if not todo and not more:
                    continue
                mine.update({k: up for k, _, up in todo}, **({'all': total} if more else {}))
                save_json(STATE, self.state)
                if cfg['alerts'] and 'vorseal' not in cfg['alerts_off']:
                    cost = sum((up - have) * (VORSEALS[k][1] or 0) for k, have, up in todo)
                    what = ['**%s** tier %d' % (VORSEALS[k][0], up) for k, _, up in todo] + (['**%d** from missions, quests, titles or NMs' % more] if more else [])
                    await self.alert('🌀 **%s** can buy a new vorseal: %s%s. Affi, Dremi and Shiftrix sell them, kupo!' % (
                        n, ', '.join(what), ', for %s silt (you have %s)' % (format(cost, ','), format(v.get('silt') or 0, ',')) if cost else ''), kind='vorseal')

        async def friends(self, it):
            """Everyone with a Bridge on this server: read off the cards their PCs post here."""
            await it.response.defer(ephemeral=True, thinking=True)
            cards, me = [], self.user.id

            async def look(c):
                p = c.permissions_for(c.guild.me)
                if not (p.view_channel and p.read_message_history):
                    return
                # only what whoever pressed can see too
                seen = not (hasattr(it.user, 'guild') and it.user.guild == c.guild) or c.permissions_for(it.user).view_channel
                try:
                    async for m in c.history(limit=30):
                        if m.author.id == me and m.embeds:
                            x = read_card(m.embeds)
                            if x:
                                self.card_chans.add(c.id)
                                if seen:
                                    cards.append(x)
                except discord.HTTPException as e:
                    log.info('friends: #%s not read: %s', c.name, e)
            now = time.time()
            chans = [c for g in self.guilds for c in g.text_channels]
            if now - self.friends_all < 600:   # where cards are doesn't change much
                chans = [c for c in chans if c.id in self.card_chans]
            else:
                self.friends_all = now
            for i in range(0, len(chans), 5):
                await asyncio.gather(*(look(c) for c in chans[i:i + 5]))
            text, n = friends_text(cards, now)
            e = discord.Embed(title='Friends: %d online' % n, description=text, colour=0x3BA55D if n else 0x747F8D)
            e.set_footer(text='Everyone whose PC runs Bridge and its bot on this server.')
            v = discord.ui.View(timeout=None)
            # v1.31.0 (Mark, 12-31 03:51): a row for each friend who is on. Home and Stock Up are the
            # buttons of the friend's own card: his PC's bot gets the press, and decides whether you may
            on = [c for c in sorted(newest_cards(cards).values(), key=lambda c: c['name']) if is_on(c, now) and c['pc'] and c['pc'] != PC]
            self.friends_on = [c['name'] for c in on]
            for r, c in enumerate(on[:4]):
                who = cfg['nicknames'].get(c['name'], c['name'])
                for label, to in (('Home', 'bridge|%s|%s|b:home' % (c['pc'], c['name'])), ('Stock Up', 'bridge|%s|%s|b:stockup' % (c['pc'], c['name'])),
                                  ('Disband', 'bridge|%s|%s|b:disband' % (c['pc'], c['name'])), ('Invite', cid(ALL, 'i:' + c['name']))):
                    if len(to) <= 100:
                        v.add_item(discord.ui.Button(label='%s: %s' % (who[:20], label), row=r, custom_id=to,
                                                     style=discord.ButtonStyle.success if label == 'Invite' else discord.ButtonStyle.primary))
            i = next((i for i, b in enumerate(buttons) if b.get('show') == 'friends'), None)
            if i is not None:
                v.add_item(discord.ui.Button(label='Refresh', style=discord.ButtonStyle.secondary, custom_id=cid(ALL, 'b:' + keys[i]), row=min(4, len(on))))
            for label, act in (('Invite all', 'invite'), ('Everyone home', 'home'), ('Everyone stock up', 'stock'), ('Update everyone', 'update')) if on else ():
                v.add_item(discord.ui.Button(label=label, row=min(4, len(on)), custom_id=cid(ALL, 'e:' + act),
                                             style=discord.ButtonStyle.success if act == 'invite' else discord.ButtonStyle.primary))
            await it.edit_original_response(embed=e, view=v)

        def me_on(self):
            now, st = time.time(), game.statuses()
            return next((n for n in own if n in st and age(st[n], now) <= FRESH), None)

        async def everyone(self, it, what):
            """v1.34.0: asks first; the Yes goes to every PC's bot at once (all_do)."""
            names = [x for x in [self.me_on()] + self.friends_on if x]
            v = discord.ui.View(timeout=None)
            v.add_item(discord.ui.Button(label='Yes, everyone', style=discord.ButtonStyle.danger, custom_id='bridge|*|%s|e:%s' % (PC, what)))
            await it.response.send_message('%s: %s. %s OK?' % (
                {'home': '🏠 Everyone warps home', 'stock': '🛒 Everyone goes shopping', 'update': '🔧 Everyone updates the addons'}[what], ', '.join('**%s**' % x for x in names) or 'nobody is on',
                'A farm stops and starts again after it; whoever fights is left alone.' if what == 'update' else 'Whoever is farming stops that.'), view=v, ephemeral=True)

        async def all_do(self, it, asker, what):
            """Every PC's bot gets this press. Each does it for its own character when the presser may; only
            the asker's PC answers, because Discord takes one answer."""
            cmd, n, may = {'home': 'aa warp', 'stock': 'aa buy stockup', 'update': 'bridge update all'}.get(what), self.me_on(), self.allowed(it.user.id)
            if cmd and n and may and not self.updating:
                s = game.statuses()[n]
                f, a = farm_info(s, time.time()), s.get('aa') or {}
                busy = a.get('mode') == 'farm' or bool(f and f['running'] and f['age'] < 90)
                log.info('%s (%s) -> everyone, here %s: %s', it.user, it.user.id, n, cmd)
                self.watch.quiet[n] = time.time() + QUIET
                again = self.state['farms'].get(n)
                if what == 'update':
                    game.send(n, ['bridge farm after ' + again, 'bridge update all now'] if busy and again and not bad_command(again) and s.get('status') != 'engaged' else [cmd])
                else:
                    game.send(n, ([self.stop_farm(a), 'wait 3'] if busy else []) + [cmd])
            if asker == PC:
                others = ', '.join('**%s**' % x for x in self.friends_on)
                await it.response.send_message(("You're not on this PC's list." if not may else '✅ Sent to **%s**' % n if n else 'Nobody of yours is on here') + (
                    '. Asked the PCs of %s too; they do it if you are on their list and they have Bridge %s or newer.%s' % (others, '1.35' if what == 'update' else '1.34', ' In two minutes, Refresh shows whose addons are still outdated.' if what == 'update' else '') if others else '.'), ephemeral=True)

        async def invite_all(self, it):
            """One after the other: AutoAttack does one invite at a time and waits until it is accepted."""
            me = self.me_on()
            if not me:
                await it.response.send_message('Nobody of yours is on here, kupo.', ephemeral=True)
                return
            await it.response.defer(ephemeral=True, thinking=True)
            party = lambda: {p.get('name') for p in (game.statuses().get(me) or {}).get('party') or []}
            done = {}
            for n in self.friends_on[:5]:
                if n in party():
                    done[n] = 'already in the party'
                    continue
                done[n] = 'inviting…'
                await it.edit_original_response(content='\n'.join('**%s**: %s' % x for x in done.items()))
                pos, end = game.out_size(me), time.time() + 100
                log.info('%s (%s) -> %s: aa invite %s', it.user, it.user.id, me, n)
                game.send(me, ['aa invite ' + n])
                done[n] = 'has not joined after 100 s'
                while time.time() < end:
                    await asyncio.sleep(2)
                    if n in party():
                        done[n] = '✅ joined'
                        break
                    why = next((l for l in game.out_since(me, pos) if 'invite cancelled' in l or 'is busy' in l), None)
                    if why:
                        done[n] = '⚠️ ' + (answer([why]) or ('',))[0][:200]
                        break
                await it.edit_original_response(content='\n'.join('**%s**: %s' % x for x in done.items()))
                if done[n].startswith('has not'):   # AutoAttack still waits for this one
                    break

        async def clean(self, it, do=None):
            """v1.34.0: what piles up in the Windower folder, oldest first out: into the Recycle Bin."""
            if not (it.user.id in self.targets() or cfg['owner_allowed'] and it.user.id in self.owners):
                await it.response.send_message("Only this PC's player can do that, kupo.", ephemeral=True)
                return
            if do:
                await it.response.edit_message(content='🧹 Moving them to the Recycle Bin…', embed=None, view=None)
            else:
                await it.response.defer(ephemeral=True, thinking=True)
            root, said = os.path.normpath(os.path.join(game.data, '..', '..', '..')), ''
            if do:
                g = next((g for g in await asyncio.to_thread(clean_groups, root, time.time()) if g['key'] == do), None)
                if g:
                    log.info('%s (%s) cleans up: %s, %d', it.user, it.user.id, g['name'], len(g['paths']))
                    left = await asyncio.to_thread(recycle, g['paths'])
                    said = '✅ %s: %d moved to the Recycle Bin.' % (g['name'], len(g['paths']) - left) + (' %d could not be moved.' % left if left else '')
            groups = await asyncio.to_thread(clean_groups, root, time.time())
            v = discord.ui.View(timeout=None)
            for g in groups:
                if g['paths']:
                    v.add_item(discord.ui.Button(label='%s (%s)' % (g['name'], size_text(g['size'])), style=discord.ButtonStyle.primary, custom_id=cid(ALL, 'c:' + g['key'])))
            e = discord.Embed(title='Clean up %s' % PC, description=(said + '\n\n' if said else '') + '\n'.join('**%s** older than %d days: %s' % (
                g['name'], g['days'], '%s, %s' % (format(len(g['paths']), ','), size_text(g['size'])) if g['paths'] else 'nothing') for g in groups))
            e.set_footer(text='A button moves them to the Recycle Bin, so you can take them back until you empty it.')
            await it.edit_original_response(content=None, embed=e, view=v)

        async def mute(self, it):
            now = time.time()
            marks['mute'] = 0 if marks['mute'] > now else int(now + 3600)
            self.state['mute_until'], self.next_cards = marks['mute'], 0
            save_json(STATE, self.state)
            await it.response.send_message('🔕 No alerts from %s until <t:%d:t>, kupo. Press it again to turn them back on.' % (PC, marks['mute']) if marks['mute'] else
                                           '🔔 Alerts from %s are on again, kupo!' % PC, ephemeral=True)

        async def alert(self, text, view=None, pics=(), private=False, kind=''):
            if kind and time.time() < marks['mute']:
                log.info('muted (%s)', kind)
                return
            log.info('ALERT %s', '(a tell)' if private else text)
            for uid in self.targets():
                try:
                    more = {'view': view} if view else {}
                    if kind in cfg['alerts_silent']:
                        more['silent'] = True
                    if pics:
                        more['files'] = [discord.File(io.BytesIO(b), n) for n, b in pics]
                    await (self.get_user(uid) or await self.fetch_user(uid)).send(text, **more)
                except discord.HTTPException as e:
                    log.warning('alert to %s not delivered: %s', uid, e)

        async def gone_later(self, it):
            keep = min(14, float(cfg['clear_minutes'] or 0)) * 60
            if keep:
                await asyncio.sleep(keep)
                await self.erase(it)

        async def tidy(self, it):
            """Only the newest answer stays: Discord on a computer keeps every "only you can see this"
            message until it is reloaded. A new answer deletes the one before; the last goes in time."""
            for _ in range(25):   # Discord wants its answer within 3 s
                if it.response.is_done():
                    break
                await asyncio.sleep(0.2)
            t, kind = it.response.type, discord.InteractionResponseType
            if t in (kind.channel_message, kind.deferred_channel_message):   # a new message
                old = self.answers.get(it.user.id)
                self.answers[it.user.id] = (it, time.time())
                if old:
                    await self.erase(old[0])
            elif t in (kind.message_update, kind.deferred_message_update) and it.user.id in self.answers:   # the same one, still in use
                self.answers[it.user.id] = (it, time.time())

        async def erase(self, it):
            try:
                await it.delete_original_response()
            except discord.HTTPException:   # dismissed by hand already
                pass

        async def on_interaction(self, it):
            if it.type is not discord.InteractionType.component:
                return
            p = str((it.data or {}).get('custom_id')).split('|')
            if len(p) == 4 and p[:2] == ['bridge', '*'] and p[3].startswith('e:'):   # for every PC
                try:
                    await self.all_do(it, p[2], p[3][2:])
                except discord.HTTPException as e:
                    log.warning('everyone: %s', e)
                return
            if len(p) != 4 or p[0] != 'bridge' or p[1] != PC:
                if len(p) == 4 and p[3] in LOGS_ACTS and self.keeper():
                    self.later(self.fetch_logs())   # every PC's bot hears every press: the release PC gets ready
                return   # another PC's card
            name, act = p[2], p[3]
            self.later(self.gone_later(it) if act.startswith('i:') else self.tidy(it))   # an invite leaves the Friends page there
            # the card's character is not on: commands go to this PC's inbox (all.txt), and
            # whoever is logged in, or logs in next, runs them
            s, now = game.statuses().get(name), time.time()
            to = name if s and age(s, now) <= FRESH else ALL
            seen = game.who(name, now) or name   # for what needs one window
            try:
                if act.startswith('t:') and it.user.id in self.targets():
                    await it.response.send_modal(TellBox(self, name, act[2:]))
                elif act in ('x:raise', 'x:home') and (self.allowed(it.user.id) or it.user.id in self.targets()):
                    await self.ko(it, name, act[2:])
                elif not self.allowed(it.user.id):
                    log.info('REFUSED %s (%s) on %s', it.user, it.user.id, name)
                    await it.response.send_message("You're not on the list for %s. Its owner can add your user ID: `%d`" % (name, it.user.id), ephemeral=True)
                elif re.fullmatch(r'i:[A-Za-z]{2,15}', act):   # from the Friends page: whoever is on here invites
                    await self.run_commands(it, to, ['aa invite ' + act[2:]])
                elif act == 'e:invite':
                    await self.invite_all(it)
                elif act in ('e:home', 'e:stock', 'e:update'):
                    await self.everyone(it, act[2:])
                elif act.startswith('c:'):
                    await self.clean(it, act[2:])
                elif act.startswith('g:'):
                    await self.gear(it, name, act[2:])
                elif re.fullmatch(r'p[1-4]', act):
                    await self.frame_portrait(it, name, pick=int(act[1]) - 1)
                elif act.startswith('v:'):
                    await self.vorseals(it, name, (it.data.get('values') or [''])[0] if act == 'v:pick' else '')
                elif act.startswith('k:'):
                    await self.frame_portrait(it, name, do=act[2:])
                elif act.startswith('j:'):
                    await self.bag_page(it, name, act[2:])
                elif act == 'cmd':
                    await it.response.send_modal(CommandBox(self, to, card_of=name))
                else:
                    yes = act.startswith('y:')
                    if act[:2] not in ('b:', 'y:') or act[2:] not in keys:
                        await it.response.send_message('That button is from an older version. The card gets new ones in a moment, kupo.', ephemeral=True)
                        return
                    i = keys.index(act[2:])
                    b = buttons[i]
                    if (b.get('farm') in ('di', 'tomb', 'stockup', 'fight') or any('{farm}' in c for c in b.get('commands', ()))) and own and name not in own:
                        await it.response.send_message('%s is not one of your farmers, kupo. If you mean it, type it in Command….' % name, ephemeral=True)
                        return
                    if self.updating and (b.get('farm') or any('{farm}' in c for c in b.get('commands', ()))):
                        await it.response.send_message('The addons are being updated, kupo. Give it a minute.' + (
                            ' **%s** starts again by itself after that.' % self.after if self.after else ''), ephemeral=True)
                        return
                    if b.get('show') == 'farm':
                        await self.farm_status(it, name)
                    elif b.get('show') == 'party':
                        await self.party_status(it, name)
                    elif b.get('farm') == 'di':
                        await self.start_farm(it, name, i, yes, 'aa farm beads', 'Domain Invasion', 'DI')
                    elif b.get('farm') == 'tomb':
                        await self.start_farm(it, name, i, yes, 'aa farm tomb', 'Tomb bats', 'the Tomb')
                    elif b.get('farm') == 'home':
                        await self.leave_farm(it, to, i, yes, 'aa warp', 'warp home')
                    elif b.get('farm') == 'fight':
                        await self.leave_farm(it, name, i, yes, 'aa fight', 'start aa fight')
                    elif b.get('farm') == 'stockup':
                        await self.leave_farm(it, name, i, yes, 'aa buy stockup', 'go shopping')
                    elif b.get('farm') == 'disband':
                        await self.disband(it, name, i, yes)
                    elif b.get('farm') == 'update_aa':
                        await self.update_addons(it, seen, i, yes)   # an own list of buttons from before v1.14
                    elif b.get('show') == 'gear':
                        await self.gear(it, name)
                    elif b.get('show') == 'screen':
                        await self.screenshot(it, seen)
                    elif b.get('show') == 'portrait':
                        await self.new_portrait(it, name)
                    elif b.get('show') in ('inventory', 'junk'):
                        await self.bag_page(it, seen)
                    elif b.get('show') == 'unstick':
                        await self.unstick(it, seen, i, yes)
                    elif b.get('show') == 'vorseals':
                        await self.vorseals(it, name)
                    elif b.get('show') == 'friends':
                        await self.friends(it)
                    elif b.get('show') == 'clean':
                        await self.clean(it)
                    elif b.get('show') == 'logs':
                        await self.send_logs(it, name)
                    elif b.get('show') == 'mute':
                        await self.mute(it)
                    elif b.get('show') == 'shutdown':
                        await self.shutdown(it, to, i, yes)
                    elif b.get('show') == 'update':
                        await self.update_addons(it, seen, i, yes)
                    elif 'edit' in b:
                        await it.response.send_modal(CommandBox(self, to, b['edit'], card_of=name))
                    elif b.get('confirm') and not yes:
                        v = discord.ui.View(timeout=None)
                        v.add_item(discord.ui.Button(label='Yes, ' + b['label'], style=discord.ButtonStyle.danger, custom_id=cid(to, 'y:' + keys[i])))
                        await it.response.send_message('%s on %s? This can log the character out.' % (b['label'], PC if to == ALL else to), view=v, ephemeral=True)
                    else:
                        # a farm is this character's own: never started on a mule
                        await self.run_commands(it, name if any('{farm}' in c for c in b['commands']) else to, b['commands'])
            except discord.HTTPException as e:
                if e.code != 10008:   # its answer was dismissed, or replaced by a newer one
                    log.warning('button: %s', e)

        # --- pictures ---
        def pic(self, name, s):
            job = re.match(r'[A-Z]+', str((s or {}).get('job') or ''))
            for fn in ([name + '_' + job.group(0)] if job else []) + [name]:
                p = os.path.join(PORTRAITS, fn + '.png')
                if os.path.isfile(p):
                    return p

        async def shots(self, name, command, want, limit):
            """Has the game take screenshots and returns them as pictures; its files are removed."""
            from PIL import Image
            async with self.camera:
                before, pos = set(game.screens()), game.out_size(name)
                game.send(name, [command])
                end, new, sizes = time.time() + limit, [], None
                while time.time() < end:
                    await asyncio.sleep(1)
                    for l in game.out_since(name, pos):
                        m = re.search(r'portrait: (not now|stopped) ?\((.*)\)', l)
                        if m:
                            limit = 0
                            why = m.group(2)
                    now = game.screens()
                    new = sorted((p for p in now if p not in before), key=lambda p: (now[p], p))
                    got = [os.path.getsize(p) for p in new]
                    if limit == 0:
                        break
                    if len(new) >= want and got == sizes and min(got) > 0:
                        break
                    sizes = got
                else:
                    game.withdraw(name, [command])
                    why = 'its screenshot command wrote no file'
                pics = []
                for p in new[:want]:
                    try:
                        with Image.open(p) as im:
                            pics.append(im.convert('RGB'))
                        os.remove(p)
                    except (OSError, SyntaxError) as e:
                        log.warning('screenshot %s: %s', p, e)
                return (pics, None) if len(pics) == want else ([], why if limit == 0 or len(new) < want else 'a screenshot could not be read')

        async def window(self, name):
            try:
                im, why = await asyncio.wait_for(asyncio.to_thread(grab, name), 10)
            except (OSError, ValueError, AttributeError, asyncio.TimeoutError) as e:
                im, why = None, 'the window picture failed (%s %s)' % (type(e).__name__, e)
            if not im:
                log.info('window picture of %s: %s', name, why)
            return im, why

        async def turns(self, name, fast=False):
            """bridge portrait: Bridge turns the character and says when; four window pictures.
            fast: quicker, half way round first, and what there is when it is cut short: {turn: picture}."""
            cmd = 'bridge portrait fast' if fast else 'bridge portrait'
            async with self.camera:
                pos, pics, end = game.out_size(name), {}, time.time() + 30
                game.send(name, [cmd])
                while time.time() < end:
                    await asyncio.sleep(0.1 if fast else 0.25)
                    text = '\n'.join(game.out_since(name, pos))
                    m = re.search(r'portrait: (?:not now|stopped) ?\((.*)\)', text)
                    if m and fast and pics:
                        return {i - 1: p for i, p in pics.items()}, None
                    if m:
                        return [], m.group(1)
                    for i in map(int, re.findall(r'portrait: shot (\d)', text)):
                        if i not in pics:
                            pics[i], why = await self.window(name)
                            if not pics[i]:
                                return [], why
                    if 'portrait: done' in text and fast:
                        return {i - 1: p for i, p in pics.items()}, None if pics else 'a picture was missed'
                    if 'portrait: done' in text:
                        pics = [pics[i] for i in sorted(pics)]
                        if len(pics) == 4 and len({p.size for p in pics}) == 1:
                            return pics, None
                        return [], 'a picture was missed'
                game.withdraw(name, [cmd])
                return [], 'Bridge did not answer'

        async def portraits(self, name):
            im, why = await self.window(name)
            if im:
                pics, why = await self.turns(name)
            else:
                pics, more = await self.shots(name, 'bridge portrait files', 4, 25)
                why = None if pics else '%s; Windower: %s' % (why, more)
            if not pics:
                return None, why
            await asyncio.to_thread(Cutter.ready)
            return await asyncio.to_thread(prepare, pics), None

        def keep_portrait(self, name, pic, job=None):
            s = game.statuses().get(name) or {}
            job = re.match(r'[A-Z]+', job or str(s.get('job') or ''))
            os.makedirs(PORTRAITS, exist_ok=True)
            pic.save(os.path.join(PORTRAITS, name + ('_' + job.group(0) if job else '') + '.png'))
            self.next_cards = 0

        def maybe_portrait(self, st, now):
            """Anyone on this PC without a portrait (for this job) gets one by itself, once the character
            has stood still for a minute. MuleLogger's characters rarely do: Bridge holds their
            /logout instead and asks for the picture (asked_)."""
            self.beat(now)
            for n, s in st.items():
                if age(s, now) > FRESH or not s.get('pos'):
                    continue
                o = self.on.get(n)
                if not o or s['updated'] - o['seen'] > 20:   # just logged in
                    o = self.on[n] = {'pos': None, 'still': now}
                    self.tries.pop(n, None)
                o['seen'] = s['updated']
                job = re.match(r'[A-Z]+', str(s.get('job') or ''))
                if job and job.group(0) != o.get('job'):   # changed jobs: the new gear goes on first, then 20 s are enough
                    if o.get('job'):
                        o['still'], o['wait'] = now, 20
                        self.tries.pop(n, None)
                    o['job'] = job.group(0)
                if s['pos'] != o['pos'] or s.get('activity') != 'standing':
                    o['pos'], o['still'] = s['pos'], now
            if not cfg['auto_portrait'] or not PIL_OK or self.camera.locked():
                return
            for n, s in st.items():
                o = self.on.get(n)
                job = re.match(r'[A-Z]+', str(s.get('job') or ''))
                if not o or not job or age(s, now) > 12 or s.get('activity') != 'standing' or (s.get('aa') or {}).get('mode'):
                    continue
                f = farm_info(s, now)
                if f and f['running'] and f['age'] < 90 or os.path.isfile(os.path.join(PORTRAITS, '%s_%s.png' % (n, job.group(0)))):
                    continue
                own = os.path.isfile(os.path.join(PORTRAITS, n + '.png'))   # his own picture
                if own:
                    continue
                if now - o['still'] < o.get('wait', 60) or s.get('idle', 0) < 60:
                    continue
                tried, last = self.tries.get(n, (0, 0))
                bad = self.fails.get((n, job.group(0)), 0)   # pictures that could not be used
                if tried >= 4 or bad >= 6 or now - last < 300:
                    continue
                self.tries[n] = (tried + 1, now)
                self.shoot_now(n, job.group(0))
                return

        async def auto_portrait(self, n, job, lenient):
            """Four quick pictures, the one with the face, your last background and border, saved."""
            try:
                im, why = await self.window(n)   # minimized: don't turn him for nothing
                if not im:
                    self.no_window = time.time() + 300   # Bridge holds no logout for that long
                pics, why = await self.turns(n, True) if im else (None, why)
                if pics:
                    look = self.state.get('frame', {}).get(n) or {}
                    last = self.state.get('look') or next((c for c in self.state.get('frame', {}).values() if 'back' in c), {})

                    def work():
                        Cutter.ready()
                        Face.ready()
                        keys = sorted(pics)
                        res = dict(zip(keys, prepare([pics[k] for k in keys])))
                        i, how = pick_front(res)
                        if i is None:
                            return None, how
                        r = res[i]
                        x, y, z = r['frame']
                        # framed the way you did the last one
                        f = [x + look.get('dx', 0) * z, y + look.get('dy', 0) * z, look.get('z', 1) * z]
                        back = look.get('back') or ('game' if look.get('bg') else last.get('back', 'crystal'))
                        if not r['sure'] or not r['cut'] and back != 'game' and not lenient:
                            return None, how + ', but not made out'
                        return finish(r, f, back, look.get('edge') or last.get('edge', 'gold'), light=look.get('light', 0)), how
                    pic, why = await asyncio.to_thread(work)
                    if pic:
                        self.keep_portrait(n, pic, job)
                        why = 'taken (%s)' % why
                    else:
                        self.fails[n, job] = self.fails.get((n, job), 0) + 1
                log.info('portrait of %s: %s', n, why)
            except Exception:
                log.exception('portrait')

        def offline(self, name):
            s = game.statuses().get(name)
            return None if s and age(s, time.time()) <= FRESH else '**%s** on %s is offline, or Bridge is not loaded in that game. Nothing was done, kupo.' % (name, PC)

        async def new_portrait(self, it, name):
            why = self.offline(name) or (None if PIL_OK else NO_PIL)
            if why:
                await it.response.send_message(why, ephemeral=True)
                return
            await it.response.defer(ephemeral=True, thinking=True)
            if not Cutter.there():
                await it.edit_original_response(content='The first time takes a few minutes: getting the background remover (about 40 MB). Stand still, kupo...')
            job = (game.statuses().get(name) or {}).get('job')   # the one in the pictures, whatever he is when you save
            pics, why = await self.portraits(name)
            if not pics:
                await it.edit_original_response(content='No portrait, kupo: %s.' % why)
                return
            c = self.state.get('frame', {}).get(name) or self.state.get('look') or {}   # the look you chose last
            back, edge = c.get('back', 'crystal'), c.get('edge', 'gold')
            self.picks[name] = {'job': job, 'pics': pics, 'i': None, 'f': None, 'back': back, 'edge': edge, 'light': c.get('light', 0)}
            v = discord.ui.View(timeout=None)
            for i in range(4):
                v.add_item(discord.ui.Button(label=str(i + 1), style=discord.ButtonStyle.primary, custom_id=cid(name, 'p%d' % (i + 1))))
            await it.edit_original_response(content='Which one, kupo? Next you can move it and choose its background and border.' + ('' if any(r['cut'] for r in pics) else '\n-# The background could not be taken out this time.'), attachments=[discord.File(png(sheet(
                [finish(r, r['frame'], back, edge, 360, c.get('light', 0)) for r in pics])), 'portraits.png')], view=v)

        async def frame_portrait(self, it, name, pick=None, do=None):
            """After the choice: move and zoom until it is right, then save."""
            k = self.picks.get(name)
            if not k:
                await it.response.send_message('Those are gone. Press New portrait again.', ephemeral=True)
                return
            if do == 'n':
                pick = ((k['i'] or 0) + 1) % 4
            chosen = str(((it.data or {}).get('values') or [''])[0])
            if do == 'back' and chosen in BACKS:
                k['back'] = chosen
            elif do == 'edge' and chosen in EDGES:
                k['edge'] = chosen
            if pick is not None or k['i'] is None:
                # another picture keeps the framing you had, as far from the head as before
                new = k['pics'][pick or 0]['frame']
                if k['i'] is None:
                    k['f'] = list(new)
                else:
                    o = k['pics'][k['i']]['frame']
                    k['f'] = [new[0] + k['f'][0] - o[0], new[1] + k['f'][1] - o[1], k['f'][2]]
                k['i'] = pick or 0
            r, f = k['pics'][k['i']], k['f']
            im = r['im']
            if do in ('u', 'd', 'l', 'r'):   # the arrows move him inside the border
                f[0] += {'l': .08, 'r': -.08}.get(do, 0) * f[2]
                f[1] += {'u': .08, 'd': -.08}.get(do, 0) * f[2]
            elif do in ('b', 'x'):
                k['light'] = max(-6, min(6, k['light'] + (1 if do == 'b' else -1)))
            elif do in ('+', '-'):
                z = f[2] * (.8 if do == '+' else 1.25)
                z = max(40, min(z, im.width, im.height))
                f[1] += (f[2] - z) / 2
                f[2] = z
            f[0] = max(f[2] / 2, min(f[0], im.width - f[2] / 2))
            f[1] = max(0, min(f[1], im.height - f[2]))
            pic = await asyncio.to_thread(finish, r, f, k['back'], k['edge'], 320, k['light'])
            if do == 's':
                self.keep_portrait(name, pic, k.get('job'))
                if r['sure']:   # the automatic ones for other jobs copy this framing
                    x, y, z = r['frame']
                    self.state.setdefault('frame', {})[name] = {'i': k['i'], 'dx': (f[0] - x) / z, 'dy': (f[1] - y) / z, 'z': f[2] / z, 'back': k['back'], 'edge': k['edge'], 'light': k['light']}
                self.state['look'] = {'back': k['back'], 'edge': k['edge']}   # for characters without a portrait
                save_json(STATE, self.state)
                self.picks.pop(name, None)
                await it.response.edit_message(content='Saved. It will be on the card in a moment, kupo!', attachments=[], view=None)
                return
            v = discord.ui.View(timeout=None)
            for row, group in enumerate(((('⬆️ Up', 'u'), ('⬇️ Down', 'd'), ('⬅️ Left', 'l'), ('➡️ Right', 'r'), ('☀️ Brighter', 'b')),
                                         (('Closer', '+'), ('Wider', '-'), ('Next picture', 'n'), ('Save', 's'), ('🌙 Darker', 'x')))):
                for label, a in group:
                    v.add_item(discord.ui.Button(label=label, custom_id=cid(name, 'k:' + a), row=row,
                                                 style=discord.ButtonStyle.success if a == 's' else discord.ButtonStyle.secondary))
            for row, (what, act, all_, now) in enumerate((('Background', 'back', BACKS, k['back'] if r['cut'] else 'game'), ('Border', 'edge', EDGES, k['edge'])), 2):
                sel = discord.ui.Select(custom_id=cid(name, 'k:' + act), row=row, disabled=act == 'back' and not r['cut'])
                for key, label in all_.items():
                    sel.add_option(label='%s: %s' % (what, label), value=key, default=key == now)
                v.add_item(sel)
            await it.response.edit_message(content='Picture %d. The arrows move the character inside the border, kupo.' % (k['i'] + 1),
                                           attachments=[discord.File(png(pic), 'portrait.png')], view=v)

        def farms(self, name):
            """What it is farming, in words, or None."""
            now = time.time()
            s = game.statuses().get(name) or {}
            f, a = farm_info(s, now), s.get('aa') or {}
            if age(s, now) > FRESH:
                return None
            if f and f['running'] and f['age'] < 90:
                return many(f['item']) if f.get('item') else farming(a) or 'something'
            return (farming(a) or 'something') if a.get('mode') == 'farm' else None

        async def update_addons(self, it, name, i, yes):
            """bridge update all: the game loads, updates and enters them in init.txt by itself; this
            shows how far it is. A new bridge_bot.py restarts the bot (loop_), after the answer."""
            why = self.offline(name) or ('An update is running already, kupo.' if self.updating else None)
            if why:
                await it.response.send_message(why, ephemeral=True)
                return
            farm, s = self.farms(name), game.statuses().get(name) or {}
            fight = s.get('status') == 'engaged'

            def yes_view(label):
                v = discord.ui.View(timeout=None)
                v.add_item(discord.ui.Button(label=label, style=discord.ButtonStyle.danger, custom_id=cid(name, 'y:' + keys[i])))
                return v
            if (farm or fight) and not yes:   # v1.17.1: says how he is; Yes goes ahead
                hp = ' with %d%% HP' % s['hpp'] if s.get('hpp') is not None else ''
                foe = (s.get('target') or {}).get('name') or 'something'
                how = 'Fighting %s%s.' % (foe, hp) if fight else 'Not in a fight%s.' % hp.replace(' with', ',')
                await it.response.send_message('%s %s%s the addons%s?' % ('%s is farming %s.' % (name, farm) if farm else '**%s**:' % name, how,
                                               (' Stop the farm, update' if self.state['farms'].get(name) else ' Stop the farm and update') if farm else ' Update', ', and start it again' if farm and self.state['farms'].get(name) else ''), view=yes_view('Yes, update the addons'), ephemeral=True)
                return
            self.updating = True
            try:
                await it.response.defer(ephemeral=True, thinking=True)
                log.info('%s (%s) -> %s: update addons', it.user, it.user.id, name)
                self.watch.quiet[name] = time.time() + 300
                fresh, reload_ = [], []
                # not on this PC at all, or from before it could update itself: from GitHub; the game loads them below
                for a, was in [(a, None) for a in missing()] + [(a, installed(a[0], a[1]) or 'unknown') for a in too_old()]:
                    await it.edit_original_response(content='📥 Installing %s…' % a[0])
                    try:
                        v = await asyncio.to_thread(install, *a, was is not None)
                        fresh.append('%s v%s installed from GitHub' % (a[0], v) + (' (v%s was too old to update itself; its files are in `%s/backups`)' % (was, a[1]) if was else ''))
                        if was:
                            reload_.append('lua r ' + a[1])
                    except (OSError, ValueError, zipfile.BadZipFile) as e:
                        fresh.append('%s could not be installed: %s' % (a[0], cut(str(e), 150)))
                    log.info('install: %s', fresh[-1])
                self.after = farm and yes and self.state['farms'].get(name) or None
                if self.after and bad_command(self.after):
                    self.after = None
                cmd = (reload_ + ['wait 5'] if reload_ else []) + (['bridge farm after ' + self.after] if self.after else []) + ['bridge update all now' if yes else 'bridge update all']   # now: Bridge stops the farm itself and doesn't refuse
                pos, start, shown, step, done, older = game.out_size(name), time.time(), None, None, None, False
                game.send(name, cmd)
                while done is None and time.time() < start + 720:
                    await asyncio.sleep(1)
                    lines = game.out_since(name, pos)
                    if not lines and time.time() > start + 60:
                        game.withdraw(name, cmd)
                        break
                    for l in lines:
                        m = re.search(r' addons done: (.*)', l)
                        if m:
                            done = m.group(1)
                        elif 'REFUSED: bridge update all now' in l and not older:   # Bridge in the game from before v1.17.1
                            older = True
                            game.send(name, ['aa farm stop', 'wait 3', 'bridge update all'])
                        elif re.search(r'REFUSED: bridge update all\s*$', l):   # not the "now" of just before
                            done = 'Bridge in the game is too old for this. Type `//bridge update` there once'
                        else:
                            m = re.search(r'^[\d: -]+addons: (.*)', l)
                            step = m.group(1) if m else step
                    if step and step != shown and done is None:
                        shown = step
                        try:
                            await it.edit_original_response(content='🔧 %s' % step[:1500])
                        except discord.HTTPException:   # another answer took its place
                            pass
                NEWEST['at'] = self.next_cards = 0
                # v1.35.0 (Mark, 12-31 13:39: "may not have two way communication ... it then said everything was updated"):
                # not only what was said on the way, but what runs in the game now
                asked, checked, end = time.time(), None, time.time() + 45
                refused = bool(done and re.match(r'not now|still fighting|Bridge in the game is too old', done) or done and 'nothing was changed' in done)
                if not refused and (done is not None or step):
                    try:
                        await it.edit_original_response(content='🔎 Looking what runs in the game now…')
                    except discord.HTTPException:
                        pass
                    await asyncio.to_thread(look_newest)
                    while time.time() < end:
                        s = game.statuses().get(name) or {}
                        if (s.get('updated') or 0) > asked + 3:
                            checked = check_addons(s)
                            if all(ok for ok, _ in checked) or time.time() > asked + 25:   # addons that reload need a moment
                                break
                        await asyncio.sleep(1)
                head = '🔧 **Addons on %s**, %s\'s game' % (PC, name)
                notes = fresh + [x for x in (done or '').split(' | ') if x and not re.search(r'is up to date$| loaded$', x)]
                if checked is None and done is None and not step:
                    text = '%s\n⚠️ Nothing was updated: Bridge in that game did not answer, kupo. Is it loaded there? In the game, try `//lua r bridge`.' % head
                elif refused:
                    text = '%s\n⚠️ Nothing was updated: %s' % (head, done) + ''.join('\n- ' + x for x in fresh)
                elif checked is None:
                    text = '%s\n⚠️ **Not confirmed:** the game has not answered since the update, kupo. It may hang or be closed; have a look at it.' % head + (
                        '\nThe last word was: %s' % (done or step)[:600]) + ''.join('\n- ' + x for x in fresh)
                else:
                    text = head + ('\n**Checked in the game: everything is up to date.**' if all(ok for ok, _ in checked) else '\n**Checked in the game: not everything is up to date.**') + ''.join(
                        '\n' + l for _, l in checked) + ('\n\nWhat happened:\n' + '\n'.join('- ' + first_up(x) for x in notes) if notes else '')
                if done is not None and self.after and not refused:
                    text += '\n- **%s** starts again now' % self.after
                if 'Bridge updated' in (done or ''):
                    text += '\nThe bot restarts now; the card is fresh in about 30 seconds.'
                text += '\n-# This was only for %s. Every PC has its own card, and one without Bridge has none.' % PC
                more = {}
                if not yes and done and done.startswith(('not now', 'still fighting')):
                    more['view'] = yes_view('Update anyway')
                try:
                    await it.edit_original_response(content=text[:1900], **more)
                except discord.HTTPException:
                    pass
            finally:
                self.updating = False

        async def screenshot(self, it, name):
            # the whole screen, chat included: only for this PC's own people
            if not (it.user.id in self.targets() or cfg['owner_allowed'] and it.user.id in self.owners):
                await it.response.send_message("Only %s's player can see the screen." % name, ephemeral=True)
                return
            why = self.offline(name) or (None if PIL_OK else NO_PIL)
            if why:
                await it.response.send_message(why, ephemeral=True)
                return
            await it.response.defer(ephemeral=True, thinking=True)
            im, why = await self.window(name)
            pics = [im] if im else []
            if not im:
                pics, more = await self.shots(name, 'screenshot png', 1, 15)
                why = '%s. Windower: %s.' % (why, more)
            if not pics:
                await it.edit_original_response(content='No picture, kupo: %s' % why)
                return
            pics[0].thumbnail((1920, 1920))
            await it.edit_original_response(content='**%s**, <t:%d:T>' % (name, time.time()), attachments=[discord.File(png(pics[0], 'JPEG'), 'screen.jpg')])

        async def gear(self, it, name, which=None):
            """The Gear page: what you wear, and the review of a job's set pieces (gear_review.py).
            which: now / tp / ws / idle, or <view>:<job>:<page>."""
            s = game.statuses().get(name) or {}
            here = (re.match(r'[A-Z]{3}', str(s.get('job') or '')) or [''])[0]
            view, job, page = (str(which or 'now').split(':') + ['', '', ''])[:3]
            if view == 'pick':   # the menu: another job, the same page
                view, job, page = job, (it.data.get('values') or [''])[0], ''
            sets = s.get('gear') or {}
            if view in GEAR_SETS and job and job != here:
                view = 'over'    # only the job you are on can be seen worn
            if view in ('fix', 'stow'):
                return await self.gear_fix(it, name, view, job)
            v = discord.ui.View(timeout=None)
            files, r, why = [], None, None
            worn = {i for g in sets.values() if isinstance(g, dict) for i in g.values()}
            if not game.own_gear(name):
                why = 'The bags of %s have not been read yet, kupo. That takes about a minute after login, with Bridge v1.21 or newer in the game.' % name
            else:
                r, why = await asyncio.to_thread(gears.look, name, worn)
            jobs = sorted(set(r['jobs'] if r else ()) | ({here} if here else set()))
            job = job if job in jobs else here if here in jobs else (jobs or [''])[0]
            if view in GEAR_SETS:
                g = sets.get(view)
                if not g and view == 'now':
                    await it.response.send_message('No gear seen for %s yet, kupo.' % name, ephemeral=True)
                    return
                e = await self.gear_worn(name, view, g or {}, (s.get('gear_at') or {}).get(view))
                if PIL_OK and g:
                    im = await asyncio.to_thread(gear_grid, s.get('ffxi_path'), g)
                    files = [discord.File(png(im), 'gear.png')]
                    e.set_image(url='attachment://gear.png')
            else:
                e, pages, page = self.gear_view(name, view, job, page, r, why)
            if len(jobs) > 1:
                v.add_item(sel := discord.ui.Select(custom_id=cid(name, 'g:pick:' + ('over' if view in GEAR_SETS else view)), row=0))
                for x in jobs[:25]:
                    sel.add_option(label=JOBS.get(x, x) + (' (now)' if x == here else ''), value=x, default=x == job,
                                   description=None if r and x in r['jobs'] else 'no GearSwap file')

            def button(label, act, row, on=False, off=False, style='secondary'):
                v.add_item(discord.ui.Button(label=label, custom_id=cid(name, 'g:' + act), row=row, disabled=off, style=discord.ButtonStyle.primary if on else getattr(discord.ButtonStyle, style)))
            for k, label in GEAR_SETS.items():
                button(label, k, 1, k == view, not sets.get(k))
            if r:
                x = r['jobs'].get(job) or {}
                for k, label in (('over', 'Review'), ('move', 'To move (%d)' % len(x.get('move', ()))), ('missing', 'Missing (%d)' % len(x.get('missing', ()))),
                                 ('unused', 'Not needed (%d)' % len(r['unused'])), ('upgrade', 'Upgrades')):
                    button(label, '%s:%s' % (k, job), 2, k == view, not r['jobs'])
                button('Farm next', 'next:' + job, 3, view == 'next')
                button('Wardrobe space', 'space:' + job, 3, view == 'space')
                if view in ('over', 'move') and any(not y['house'] for y in x.get('move', ())):
                    button('Fix it', 'fix:' + job, 3, style='success')
                if view in ('move', 'space') and x.get('stow'):
                    button('Clear inventory (%d)' % len(x['stow']), 'stow:' + job, 3, style='success')
                if view not in GEAR_SETS and pages > 1:
                    button('◀ Back', '%s:%s:%d' % (view, job, page - 1), 4, off=page < 1)
                    button('Next ▶', '%s:%s:%d' % (view, job, page + 1), 4, off=page >= pages - 1)
            if which:
                await it.response.edit_message(content=None, embed=e, view=v, attachments=files)
            else:
                await it.response.send_message(embed=e, view=v, files=files, ephemeral=True)

        async def gear_worn(self, name, view, g, at):
            names = await asyncio.to_thread(game.item_names)
            augs = await asyncio.to_thread(game.augments, name)
            rows = []
            for slot in GRID:
                i = g.get(slot) or 0
                a = augs.get(i)
                rows.append('**%s** %s%s' % (slot.replace('_', ' ').capitalize(), names.get(i, ('#%d' % i,))[0] if i else '-',
                                             '\n-# ' + ', '.join(a) if a else '\n-# (you have several with different augments)' if i in augs and a is None else ''))
            how = {'now': 'What you have on right now.', 'tp': 'What you had on while swinging', 'ws': 'What you had on for your last weapon skill',
                   'idle': 'What you had on standing around'}[view] + ('' if view == 'now' else ', seen <t:%d:R>.' % at if at else ' since Bridge was loaded.')
            return discord.Embed(title='%s - %s' % (name, GEAR_SETS[view]), colour=0x5865F2, description=cut(how + '\n\n' + '\n'.join(rows), 4000))

        def gear_view(self, name, view, job, page, r, why):
            """(embed, pages, page) of one page of the review."""
            title = {'over': 'gear review', 'move': 'gear to move', 'missing': 'missing gear', 'unused': 'gear no set uses', 'upgrade': 'upgrades', 'next': 'what to farm next', 'space': 'wardrobe space'}.get(view, 'gear')
            full = {'unused': True, 'space': True}.get(view)
            e = discord.Embed(title='%s: %s' % (name if full else '%s %s' % (name, JOBS.get(job, job)), title), colour=0x5865F2)
            if not r or not r['jobs'] and view != 'space':
                e.description = why or 'There is no GearSwap file `%s_%s.lua` to compare with, kupo.' % (name, job or 'JOB')
                return e, 1, 0
            x = r['jobs'].get(job)
            if x is None and not full:
                e.description = 'There is no GearSwap file `%s_%s.lua` to compare with, kupo.' % (name, job)
                return e, 1, 0
            head, rows = '', []

            def where(y):
                l = [w.replace('sets.', '', 1) for w in y['sets']]
                return ' · ' + ', '.join(l[:2]) + (' +%d more' % (len(l) - 2) if len(l) > 2 else '') if l else ''
            if view == 'over':
                near = [y for y in x['move'] if not y['house']]
                rows = ['📦 **%d** set piece%s where they can\'t be put on%s' % (len(x['move']), '' if len(x['move']) == 1 else 's', ' (%d in reach now)' % len(near) if x['move'] else ''),
                        '🎒 **%d** in your inventory that could go into a wardrobe' % len(x['stow']),
                        '❓ **%d** named in a set, but you don\'t have them' % len(x['missing']),
                        '⬆️ **%d** exist with a higher +' % len(x['upgrade']),
                        '🗑️ **%d** no set uses, for any of your jobs' % len(r['unused'])]
                head = '' if x['move'] or x['missing'] else '✅ Every piece your sets name is there and can be put on, kupo!'
            elif view == 'move':
                rows = ['📦 **%s** in %s%s%s' % (y['name'], 'Storage ' + y['bag'].capitalize() if y.get('slip') else gear_review.LABEL.get(y['bag'], y['bag']),
                                                 ' (Porter Moogle)' if y.get('slip') else ' (Mog House)' if y['house'] else '', where(y)) for y in x['move']]
                head = 'Your sets name these, but GearSwap can only put on what is in your inventory or a wardrobe.' if rows else '✅ Nothing in the wrong bag, kupo!'
                if x['stow']:
                    rows += ['', '**In your inventory** (works, but takes up space):'] + ['🎒 %s%s' % (y['name'], where(y)) for y in x['stow']]
            elif view == 'missing':
                rows = ['❓ **%s**%s%s' % (y['name'], where(y), '\n-# you have %s: change the name in the GearSwap file' % y['instead'] if y.get('instead') else '') for y in x['missing']]
                head = 'Named in a set, but in none of your bags. GearSwap skips these.' if rows else '✅ You have everything your sets name, kupo!'
            elif view == 'upgrade':
                l = sorted(x['upgrade'], key=lambda y: (not y['used'], -y['top'], y['name']))
                rows = [('⬆️ **%s** can go to +%d%s' if y['now'] or y['top'] > 1 else '🛒 **%s**: a +%d of it exists, as an item of its own%s') % (y['name'], y['top'], '' if y['used'] else ' · not in a set') for y in l]
                head = 'The same piece exists with a higher +. The ones your sets use come first. What the step costs and where isn\'t in here.' if rows else 'Nothing with a higher + than you have, kupo.'
            elif view == 'next':
                plan = gears.next(name, job)
                if not plan:
                    e.description = 'There is no list for this job yet, kupo.'
                    return e, 1, 0
                at, todo, done = plan
                for n, y in enumerate(todo, 1):
                    got = y['have']
                    rows.append('%s**%d. %s**%s\n%s\n-# %s%s' % (
                        '\n' if n > 1 else '', n, y['get'], ' ✅ you can get it now' if got and all(a >= b for _, a, b in got) else '', y['how'], y['why'],
                        ''.join('\n%s %s: **%s** of %s' % ('✅' if a >= b else '▫️', k, format(a, ','), format(b, ',')) for k, a, b in got)))
                head = 'Best first, for the sets you use. Written %s.%s' % (time.strftime('%b %d', time.strptime(at, '%Y-%m-%d')), '\n✅ Done: ' + ', '.join(done) if done else '')
            elif view == 'unused':
                def bag(y):
                    return ', '.join(gear_review.LABEL.get(b, b) for b in y['bags'])

                def hint(y):
                    return ('augmented, look twice' if y['aug'] else 'can still be upgraded to +%d' % y['top'] if y['top'] else 'fits Storage Slip %02d' % y['slip'] if y['slip'] else
                            'Rare/Ex, may be hard to get back' if y['rare'] else 'sell or store')
                rows = ['▫️ **%s** · %s · %s' % (y['name'], bag(y), hint(y)) for y in r['unused']]
                if r['maybe']:
                    rows += ['', '**For jobs without a GearSwap file** (can\'t be judged, keep):'] + ['▫️ %s · %s · %s' % (y['name'], bag(y), '/'.join(y['for'][:4]) + ('…' if len(y['for']) > 4 else '')) for y in r['maybe']]
                if r['weapons']:
                    rows += ['', '**Weapons** (your GearSwap files leave most of them alone, and trial weapons look unused too, so judge for yourself):'] + ['▫️ %s · %s' % (y['name'], bag(y)) for y in r['weapons']]
                head = 'None of your GearSwap files (%s) or addons name these, and no other job you have leveled wears them.%s' % (', '.join(r['jobs']), '\n-# Not listed: %d level 1 pieces (costumes, crafting, gathering).' % r['tools'] if r['tools'] else '')
            elif view == 'space':
                free = 0
                loose = Counter(b for y in r['unused'] for b in y['bags'])
                for b, label in gear_review.LABEL.items():
                    t = r['bags'].get(b)
                    if t and not t.get('off'):
                        left = t['max'] - t['count']
                        free += left if b.startswith('wardrobe') else 0
                        n = round(t['count'] * 10 / t['max'])
                        rows.append('`%-10s` %s %d/%d%s' % (label, '🟩' * n + '⬛' * (10 - n), t['count'], t['max'], ' · %d not needed' % loose[b] if loose[b] and b in gear_review.CAN else ''))
                out = sum(n for b, n in loose.items() if b.startswith('wardrobe'))
                head = '**%d** free in your wardrobes%s.' % (free, ', and %d piece%s in them that no set uses' % (out, '' if out == 1 else 's') if out else '')
            page = int(page) if str(page).isdigit() else 0
            pages = max(1, -(-len(rows) // 25))
            page = min(page, pages - 1)
            e.description = cut(head + '\n\n' + '\n'.join(rows[page * 25:page * 25 + 25]), 4000).strip()
            e.set_footer(text='%sYour bags as of %s.' % ('Page %d of %d. ' % (page + 1, pages) if pages > 1 else '', time.strftime('%I:%M %p', time.localtime(r['at'])).lstrip('0')))
            return e, pages, page

        async def gear_fix(self, it, name, view, job):
            """Set pieces into a wardrobe with room: the game does it (bridge gear move)."""
            why = self.offline(name)
            r = None
            if not why:
                r, why = await asyncio.to_thread(gears.look, name)
            l = []
            if r:
                for k, x in r['jobs'].items():
                    if job in ('*', k):
                        l += [y for y in x['stow' if view == 'stow' else 'move'] if not y.get('house')]
            l = list({y['id']: y for y in l}.values())[:30]
            if not l:
                await it.response.send_message(why or 'Nothing to move any more, kupo.', ephemeral=True)
                return
            await it.response.defer(ephemeral=True, thinking=True)
            log.info('%s (%s) -> %s: gear move %s', it.user, it.user.id, name, ', '.join(y['name'] for y in l))
            cmd, pos, t0, done = ['bridge gear move ' + ','.join(str(y['id']) for y in l)], game.out_size(name), time.time(), None
            game.send(name, cmd)
            while done is None and time.time() < t0 + 90 + 12 * len(l):
                await asyncio.sleep(1)
                lines = game.out_since(name, pos)
                if not lines and time.time() > t0 + 20:
                    game.withdraw(name, cmd)
                    break
                done = next((m.group(1) for x in lines for m in [re.search(r'gear done: (.*)', x)] if m), None)
                if any('REFUSED: bridge gear' in x for x in lines):
                    break
            if not done or '=' not in done:
                text = 'Bridge is busy with another move, kupo.' if done else 'Bridge did not do it. It needs v1.21 or newer in the game: press **Update Addons**, kupo.'
            else:
                res = dict(x.split('=', 1) for x in done.split('|') if '=' in x)
                rows = ['%s **%s** %s' % ('✅' if res.get(str(y['id']), '').startswith(('moved', 'is in')) else '⚠️', y['name'], res.get(str(y['id']), 'was not tried')) for y in l]
                text = '\n'.join(rows)
            await it.edit_original_response(content=text[:1900])

        async def gear_watch(self, st, now):
            """The alert: a set piece that could be put on before lies in a bag where it can't."""
            told = self.state.setdefault('gear_ok', {})
            for n in own:
                if not st.get(n) or age(st[n], now) > FRESH or not game.own_gear(n):
                    continue
                r = await asyncio.to_thread(gears.in_reach, n)
                if not r:
                    continue
                ok, bad = r
                before, seen = set(told.get(n) or ()), self.gear_bad.setdefault(n, {})
                for k in [k for k in seen if k not in bad]:
                    del seen[k]
                l = []
                for k, (i, bag) in bad.items():
                    if k in before and now - seen.setdefault(k, now) >= 120:   # not one that is just being moved
                        l.append((k, i, bag))
                new = (before | ok) - {k for k, _, _ in l}
                if new != before:
                    told[n] = sorted(new)
                    save_json(STATE, self.state)
                if l and cfg['alerts'] and 'gear' not in cfg['alerts_off']:
                    v = None
                    if any(bag not in gear_review.HOUSE for _, _, bag in l):
                        v = discord.ui.View(timeout=None)
                        v.add_item(discord.ui.Button(label='Fix it', style=discord.ButtonStyle.success, custom_id=cid(n, 'g:fix:*')))
                    await self.alert('👕 **%s**: %s in the wrong bag, so GearSwap can\'t put %s on, kupo: %s' % (
                        n, 'a set piece is' if len(l) == 1 else '%d set pieces are' % len(l), 'it' if len(l) == 1 else 'them',
                        ', '.join('**%s** (%s)' % (gears.items[i]['name'], gear_review.LABEL.get(bag, bag)) for _, i, bag in l[:12])), view=v, kind='gear')

        # --- tells and drops ---
        async def messages(self, st):
            for n in own:
                for l in game.tail('tells', n):
                    if len(l) >= 3 and re.fullmatch(r'[A-Za-z]+', l[1]) and cfg['alerts'] and 'tell' not in cfg['alerts_off']:
                        v = discord.ui.View(timeout=None)
                        v.add_item(discord.ui.Button(label='Reply', style=discord.ButtonStyle.primary, custom_id=cid(n, 't:' + l[1])))
                        await self.alert('✉️ **%s** to **%s**: %s' % (l[1], n, cut(discord.utils.escape_markdown('|'.join(l[2:]).strip()), 1500)), view=v, private=True, kind='tell')
                want = {x.lower() for x in self.state.setdefault('drops', {}).get(n, [])}
                for l in game.tail('drops', n):
                    if want and l[1].isdigit() and cfg['alerts'] and 'drop' not in cfg['alerts_off']:
                        both = (await asyncio.to_thread(game.item_names)).get(int(l[1]))
                        if both and {x.lower() for x in both} & want:
                            await self.alert('💎 **%s**: a **%s** dropped in %s, kupo!' % (n, both[0], place(st.get(n) or {})), kind='drop')

        async def drop_list(self, it, name, item, off):
            if not self.allowed(it.user.id):
                await it.response.send_message("You're not on the list for %s." % name, ephemeral=True)
                return
            l = self.state.setdefault('drops', {}).setdefault(name, [])
            text = None
            if item and item.lower() != 'list':
                names = await asyncio.to_thread(game.item_names)
                hit = next((v[0] for v in names.values() if item.lower() in (v[0].lower(), v[1].lower())), None)
                old = next((x for x in l if x.lower() in (item.lower(), (hit or '').lower())), None)
                if off:
                    text = 'Taken off: %s.' % old if old else '%s is not on the list.' % item
                    if old:
                        l.remove(old)
                elif not hit:
                    text = 'No item called "%s". It needs the full name.' % item
                elif old:
                    text = '%s is on the list already.' % old
                else:
                    l.append(hit)
                    text = "I'll tell you when a %s drops, kupo!" % hit
                save_json(STATE, self.state)
            await it.response.send_message('%sDrop alerts for %s: %s' % (text + '\n' if text else '', name, ', '.join(l) or 'none. Add one with `alert <item>`.'), ephemeral=True)

        async def party_status(self, it, name):
            s = game.statuses().get(name) or {}
            e = discord.Embed(title='%s - party & buffs' % name, colour=0x3BA55D)
            rows = ['**%s** %s' % (p.get('name'), '(another zone)' if p.get('away') else '💀' if not p.get('hpp') else
                                   '❤️ %s%%  🪄 %s%%  ⚡ %s' % (p['hpp'], '-' if p.get('mpp') is None else p['mpp'], p.get('tp'))) for p in (party_list(s) if s else [])]
            e.add_field(name='Party', value=cut('\n'.join(rows) or 'Not seen yet.', 1000), inline=False)
            b = Counter(map(str, s.get('buffs') or []))
            e.add_field(name='Buffs', value=cut(', '.join(k if n == 1 else '%s x%d' % (k, n) for k, n in b.items()) or 'None.', 1000), inline=False)
            e.set_footer(text='as of ' + time.strftime('%H:%M:%S', time.localtime(s.get('updated') or 0)))
            await it.response.send_message(embed=e, ephemeral=True)

        # --- Inventory: what is in the bag, and what GardenHelper shall do with it ---
        def bag_items(self, name):
            s = game.statuses().get(name) or {}
            farm = ' '.join([str(self.state['farms'].get(name)), str((s.get('aa') or {}).get('what')), ' '.join(s.get('aa_farm') or [])[:2000]])
            if 'bag' not in s:
                return None, 'Bridge in the game is older than the bot. Press **Update Addons** first, kupo.'
            return game.inventory(name, s, farm)

        async def bag_page(self, it, name, do=None):
            key = (it.user.id, name)
            if do is None:
                why = self.offline(name)
                if why:
                    await it.response.send_message(why, ephemeral=True)
                    return
                await it.response.defer(ephemeral=True, thinking=True)   # the first time takes a moment
                items, auto = await asyncio.to_thread(self.bag_items, name)
                if items is None:
                    await it.edit_original_response(content=auto)
                    return
                self.junks[key] = {'items': items, 'auto': auto, 'picked': set(), 'done': None, 'note': '', 'show': 'all', 'page': 0, 'ask': None, 'bag': None, 'pull': None}
                await it.edit_original_response(**self.bag_view(name, self.junks[key]))
                return
            k = self.junks.get(key)
            if not k:
                await it.response.send_message('That list is gone. Press Inventory again.', ephemeral=True)
                return
            values = (it.data or {}).get('values') or []
            if do in ('store', 'away', 'sell', 'drop', 'full', 'advice', 'yes', 'to', 'undo'):
                if do == 'yes':
                    do, sure = k['ask'], True
                else:
                    sure = False
                if do in ('store', 'away'):
                    await self.bag_apply(it, name, 'save', away=do == 'away')
                elif do == 'to':
                    await self.bag_apply(it, name, 'send', values[0] if values else '', 1)
                elif do:
                    await self.bag_apply(it, name, do, sure=sure)
                else:   # an old button
                    await it.response.edit_message(**self.bag_view(name, k))
                return
            if do == 'other':
                await it.response.send_modal(SendBox(self, name, self.bag_targets(name, k)[0] if self.bag_targets(name, k) else ''))
                return
            k['note'] = ''
            if do == 'show':
                k['show'], k['page'] = values[0] if values else 'all', 0
            elif do in ('prev', 'next'):
                k['page'] += 1 if do == 'next' else -1
            elif do == 'items':
                part = {x['id'] for x in self.bag_shown(k)[1]}
                k['picked'] = (k['picked'] - part) | {int(v) for v in values if v.isdigit() and int(v) in part}
            elif do == 'pick':   # all that the choice shows, on every page; again = none
                all_ = {x['id'] for x in self.bag_shown(k)[0]}
                k['picked'] = k['picked'] - all_ if all_ <= k['picked'] else k['picked'] | all_
            k['ask'] = do if do == 'send' else 'save' if do in ('save', 'bag', 'pull') else None
            if do == 'save':   # start with how it is now; None = they differ, leave each as it is
                pick = [x for x in k['items'] if x['id'] in k['picked']]
                bags, pulls = {x['bag'] for x in pick}, {x['pull'] for x in pick}
                k['bag'], k['pull'] = bags.pop() if len(bags) == 1 else None, pulls.pop() if len(pulls) == 1 else None
            elif do == 'bag':
                k['bag'] = {'-': '', '*': None}.get(values[0], values[0]) if values else None
            elif do == 'pull':
                k['pull'] = not k['pull']
            await it.response.edit_message(**self.bag_view(name, k))

        def bag_targets(self, name, k):
            """Who things are mailed to: first who gets this kind of thing now, then the most used."""
            table = game.item_table(name)[0] or {}
            kinds = {x['kind'] for x in k['items'] if x['id'] in k['picked']}
            n, same = Counter(), Counter()
            spelled = {}
            for r in table.values():
                to = r.get('mail_to', '')
                if r.get('action') == 'send' and re.fullmatch(r'[A-Za-z]{3,15}', to):
                    spelled.setdefault(to.lower(), to)
                    n[to.lower()] += 1
                    if LOOT.get(r.get('type'), r.get('type') or 'Everything else') in kinds:
                        same[to.lower()] += 1
            return [spelled[t] for t in sorted(n, key=lambda t: (-same[t], -n[t]))][:24]

        async def bag_apply(self, it, name, do, to='', least=1, sure=False, away=False):
            """Writes the choice into the item table; GardenHelper goes by it from then on."""
            k = self.junks.get((it.user.id, name))
            if not k:
                await it.response.send_message('That list is gone. Press Inventory again.', ephemeral=True)
                return
            pick = [x for x in k['items'] if x['id'] in k['picked']]
            if do == 'undo':
                pick = []
            elif not pick:
                await it.response.send_message('Pick something in the list first, kupo.', ephemeral=True)
                return
            plan = {x['id']: x['rec'] if do == 'advice' else do for x in pick}
            if not sure and any(x['careful'].get(plan[x['id']]) for x in pick):
                k['ask'] = do
                await it.response.edit_message(**self.bag_view(name, k))
                return
            want, skipped, did = {}, [], []
            full_ok = game.when_full()
            for x in pick:
                a, flags = plan[x['id']], x['flags']
                clean = {'name': x['name'], 'drop_was': None, 'drop_when_full': None}
                if do == 'advice' and a and a in (x['now'], x['action']):
                    continue   # it is so already
                if not a:
                    skipped.append('%s (no advice)' % x['name'])
                elif a == 'sell' and flags & NOSALE:
                    skipped.append("%s (NPCs don't buy it)" % x['name'])
                elif a == 'send' and flags & NODELIVERY and (not flags & ACCOUNT or to.lower() in {f.lower() for f in FRIENDS}):
                    skipped.append("%s (can't be mailed%s)" % (x['name'], ' to a friend' if flags & ACCOUNT else ''))
                elif a == 'save' and do == 'save' and (k['bag'] or '').startswith('wardrobe') and not x['gear']:
                    skipped.append('%s (only gear goes into a wardrobe)' % x['name'])
                elif a == 'full' and not full_ok:
                    skipped.append('%s (needs GardenHelper v2.62 or newer)' % x['name'])
                else:
                    was = x['was'] if x['action'] == 'drop' else x['action']
                    stow = {}
                    if do == 'save':
                        stow = {f: v for f, v in (('store_bag', k['bag']), ('PullFromBags', k['pull'])) if v is not None}
                    if x['action'] != 'save':   # a number to keep stays
                        stow['min_save'] = 0
                    want[x['id']] = {'save': {**clean, 'action': 'save', **stow},
                                     'sell': {**clean, 'action': 'sell'},
                                     'send': {**clean, 'action': 'send', 'mail_to': to, 'min_mail': least, 'min_save': 0, 'mail_cap': 0},
                                     'drop': {**clean, 'action': 'drop', 'drop_was': was or None},
                                     'full': {**clean, 'action': was, 'drop_when_full': True}}[a]
                    did.append((a, x['name']))
            if do == 'undo':
                want = k['done'] or {}
            note = []
            try:
                if want:
                    before = await asyncio.to_thread(game.edit_table, name, want)
                    k['done'] = None if do == 'undo' else before
            except (OSError, ValueError) as e:
                log.warning('item table: %s', e)
                note, did, want = ['⚠️ The item table could not be changed: %s' % e], [], {}
            log.info('%s (%s) -> %s: item table %s', it.user, it.user.id, name, 'undo' if do == 'undo' else ', '.join('%s=%s' % (n, a) for a, n in did) or 'unchanged')
            items, auto = await asyncio.to_thread(self.bag_items, name)
            if items is not None:
                k['items'], k['auto'] = items, auto
                is_ = {x['id']: x for x in items}   # as the table itself says now
                for x in pick:
                    y, a = is_.get(x['id']), plan[x['id']]
                    if (a, x['name']) in did and y and y['now'] != a:
                        did.remove((a, x['name']))
                        skipped.append('%s (the table did not take it)' % x['name'])
            if do == 'undo':
                note.append('↩️ The last change is undone.' if want else 'Nothing to undo.')
            for a in RULES:
                l = [n for b, n in did if b == a]
                if l:
                    note.append('%s **%s%s**: %s' % (*RULES[a], ' to ' + to if a == 'send' else '', ', '.join(l)))
            if do == 'advice' and not did and not skipped:
                note.append('👍 It is all as advised already.')
            if skipped:
                note.append('⚠️ Not changed: ' + ', '.join(skipped))
            if not k['auto'] and any(a in ('drop', 'full') for a, _ in did):
                note.append('⚠️ `auto_drop` is off in the item table, so things are only dropped by `gh drop`.')
            # GardenHelper reads the drops again within 30 s; naming one makes it look at once
            for a, verb in (('drop', 'add'), ('full', 'full')):
                l = [n for b, n in did if b == a]
                if l and not self.offline(name):
                    game.send(name, ['gh drop %s %s' % (verb, re.sub(r'[^A-Za-z0-9]+', ' ', l[-1]).strip())])
            if do == 'save' and did and k['bag']:
                note.append('📦 Goes to: %s%s.' % (bag_name(k['bag']), ', also out of the other bags' if k['pull'] else ''))
                if away and not self.offline(name):
                    game.send(name, ['gh org'])
                    note.append('GardenHelper puts things away now.')
                elif not away:
                    note.append('It is put there at the next `gh org`: the end of `gh full`, or **Put away now**.')
            k['picked'], k['ask'], k['note'] = set(), None, '\n'.join(note)
            await it.response.edit_message(**self.bag_view(name, k))

        def bag_shown(self, k):
            """(all that the choice shows, this page of it, how many pages)."""
            by = k['show']
            l = [x for x in k['items'] if by == 'all' or by == 'new' and not x['now'] or by == 'other' and x['rec'] not in ('', x['now'], x['action'])
                 or by == 'is:' + (x['action'] or 'none') or by == 'is:full' and x['full'] or by == 'kind:' + x['kind']]
            pages = max(1, -(-len(l) // BAG_PAGE))
            k['page'] = max(0, min(k['page'], pages - 1))
            return l, l[k['page'] * BAG_PAGE:(k['page'] + 1) * BAG_PAGE], pages

        def bag_view(self, name, k):
            v = discord.ui.View(timeout=None)
            shown, part, pages = self.bag_shown(k)
            picked = [x for x in k['items'] if x['id'] in k['picked']]

            def button(label, act, style='secondary', row=2, off=False):
                v.add_item(discord.ui.Button(label=label, custom_id=cid(name, 'j:' + act), style=getattr(discord.ButtonStyle, style), row=row, disabled=off))

            def now(x):
                out = RULES[x['action']][1] if x['action'] in RULES else x['action']
                if x['action'] == 'send':
                    out += ' to %s%s' % (x['to'] or '?', ', %s or more' % x['min'] if x['min'] != '1' else '')
                elif x['action'] == 'save':
                    if x['keep'] != '0':
                        out += ' %s, rest %s' % (x['keep'], 'to ' + x['to'] if x['to'] else 'sold')
                    if x['bag']:
                        out += ' in ' + bag_name(x['bag']) + (' (from all bags)' if x['pull'] else '')
                return out + (', drop when full' if x['full'] else '')
            if k['ask'] == 'send':
                v.add_item(sel := discord.ui.Select(custom_id=cid(name, 'j:to'), row=0, placeholder='Send to...'))
                for t in self.bag_targets(name, k) or ['Shadowhammer']:
                    sel.add_option(label=t, value=t)
                button('Someone else, or more at once…', 'other', row=1)
                button('Back', 'back', row=1)
                e = discord.Embed(title='Send to whom?', colour=0x5865F2, description=cut(', '.join('**%s**' % x['name'] for x in picked) or 'Nothing is picked yet.', 3000)
                                  + '\n\nIt is mailed as soon as there is 1.')
                return {'embed': e, 'view': v}
            if k['ask'] == 'save':
                v.add_item(sel := discord.ui.Select(custom_id=cid(name, 'j:bag'), row=0, placeholder='Which bag?'))
                if len({x['bag'] for x in picked}) > 1:
                    sel.add_option(label='Each as it is now', value='*', default=k['bag'] is None)
                sel.add_option(label='No bag: stays where it is', value='-', default=k['bag'] == '')
                sel.add_option(label='First bag with room', value='bag_order', default=k['bag'] == 'bag_order', description='in the order of bag_order in the item table')
                for b, label in BAGS.items():
                    if not b.startswith('wardrobe') or picked and all(x['gear'] for x in picked):
                        sel.add_option(label=label, value=b, default=k['bag'] == b)
                button('Pull from other bags: %s' % {True: 'Yes', False: 'No', None: 'as now'}[k['pull']], 'pull', 'primary' if k['pull'] else 'secondary', 1)
                button('Save', 'store', 'success', 2, not picked)
                button('Save and put away now', 'away', 'success', 2, not (picked and k['bag']))
                button('Back', 'back', row=2)
                e = discord.Embed(title='Save in which bag?', colour=0x5865F2, description=cut(', '.join('**%s** (%s)' % (x['name'], now(x)) for x in picked) or 'Nothing is picked yet.', 2500)
                                  + '\n\n**When:** GardenHelper moves it at its `gh org` step, at the end of `gh full` and ML runs, or now with the button. '
                                  'Safe, Storage and Locker only work where the game lets you open them.\n'
                                  '**Pull from other bags:** Yes = also gathers it from your other bags into this one. No = only what is in your inventory.')
                return {'embed': e, 'view': v}
            if k['ask']:
                a = k['ask']
                bad = [x for x in picked if x['careful'].get(x['rec'] if a == 'advice' else a)]
                button('Yes, %s' % ('do it' if a == 'advice' else a + ' them'), 'yes', 'danger', 0)
                button('Back', 'back', row=0)
                e = discord.Embed(title='Sure?', colour=0xD83C3E, description=cut('\n'.join('**%s**: %s' % (x['name'], x['why']) for x in bad), 3500)
                                  + ('\n\nDropped things are gone for good.' if a != 'sell' else ''))
                return {'embed': e, 'view': v}
            note = cut(k['note'], 1200) + '\n\n' if k['note'] else ''
            first = k['page'] * BAG_PAGE
            if pages > 1:
                note += '**Items %d to %d of %d** (page %d of %d)\n' % (first + 1, first + len(part), len(shown), k['page'] + 1, pages)

            def line(x, most):
                where = ' + '.join(y for y in ('x%d' % x['n'] if x['n'] else '', '%d in the pool' % x['pool'] if x['pool'] else '') if y)
                icon, word = RULES[x['rec']]
                same = x['rec'] in (x['now'], x['action'])
                why = cut(x['why'], most) if most else ''
                return '%s**%s** %s · %s · %s' % ('✅ ' if x['id'] in k['picked'] else '', x['name'], where, now(x),
                                                  '👍' if same and x['rec'] else '%s %s' % (icon, ': '.join(y for y in (word if x['rec'] else '', why) if y)))
            for most in (200, 80, 50, 30, 15, 0):   # shorter advice before an item is cut off
                text = '\n'.join(line(x, most) for x in part)
                if len(note) + len(text) <= 4000:
                    break
            e = discord.Embed(title='%s: inventory' % name, colour=0x5865F2, description=cut(note + (text or 'Nothing here, kupo.'), 4090))
            e.set_footer(text='Item · what happens now · what Claude advises (👍 = the same). %s%d item%s. Rules count for all your characters.' % (
                'Page %d of %d, ' % (k['page'] + 1, pages) if pages > 1 else '', len(shown), '' if len(shown) == 1 else 's'))
            # row 0: what to show
            v.add_item(sel := discord.ui.Select(custom_id=cid(name, 'j:show'), row=0))
            acts, kinds = Counter(x['action'] or 'none' for x in k['items']), Counter(x['kind'] for x in k['items'])
            opts = [('all', 'Everything', len(k['items'])), ('new', 'No rule yet', sum(not x['now'] for x in k['items'])),
                    ('other', 'Claude advises something else', sum(x['rec'] not in ('', x['now'], x['action']) for x in k['items']))]
            opts += [('is:' + a, 'Now: ' + RULES[a][1], acts[a]) for a in ('save', 'sell', 'send', 'drop', 'ignore')] + [('is:full', 'Now: Drop when full', sum(x['full'] for x in k['items']))]
            opts += [('kind:' + a, a, n) for a, n in kinds.most_common(16)]
            for value, label, n in opts:
                if n or value == k['show'] or value == 'all':
                    sel.add_option(label='Show: %s (%d)' % (label[:70], n), value=value[:100], default=value == k['show'])
            # row 1: this page's items
            if part:
                v.add_item(sel := discord.ui.Select(custom_id=cid(name, 'j:items'), row=1, min_values=0, max_values=len(part), placeholder='Pick items...'))
                for x in part:
                    sel.add_option(label=cut('%s  x%d' % (x['name'], x['n'] + x['pool']), 100), value=str(x['id']), default=x['id'] in k['picked'], emoji=RULES[x['rec']][0],
                                   description=cut('now: ' + now(x), 100))
            off = not picked
            for a, style in (('save', 'success'), ('sell', 'primary'), ('drop', 'danger'), ('full', 'danger'), ('send', 'primary')):
                button(RULES[a][1] + ('…' if a in ('send', 'save') else ''), a, style, 2, off)
            button("Claude's advice", 'advice', 'success', 3, off)
            button('Pick all %d' % len(shown) if not shown or not {x['id'] for x in shown} <= k['picked'] else 'Pick none', 'pick', row=3, off=not shown)
            if k['done']:
                button('Undo', 'undo', row=3)
            if pages > 1:
                button('◀ Back', 'prev', 'primary', 3, k['page'] == 0)
                left = len(shown) - first - len(part)
                button('Next %d ▶' % min(left, BAG_PAGE) if left else 'Last page', 'next', 'primary', 3, not left)
            return {'embed': e, 'view': v}

        def stop_farm(self, a):
            return 'aa stop' if a.get('what') == 'tomb' else 'aa farm stop'   # the whole party fights there

        async def start_farm(self, it, name, i, yes, cmd, what, short_):
            now = time.time()
            s = game.statuses().get(name) or {}
            f, a = farm_info(s, now), s.get('aa') or {}
            pop = bool(f and f['running'] and f['age'] < 90)
            if age(s, now) <= FRESH and (pop or a.get('mode') == 'farm'):
                on = many(f['item']) if pop and f.get('item') else 'Domain Invasion' if pop and f.get('di') else farming(a) or 'something'
                if on == what:
                    await it.response.send_message('%s is on the %s farm already, kupo.' % (name, what), ephemeral=True)
                    return
                if not yes:
                    v = discord.ui.View(timeout=None)
                    v.add_item(discord.ui.Button(label='Yes, switch to ' + short_, style=discord.ButtonStyle.danger, custom_id=cid(name, 'y:' + keys[i])))
                    await it.response.send_message('%s is farming %s. Stop that and farm %s?' % (name, on, what), view=v, ephemeral=True)
                    return
                await self.run_commands(it, name, [self.stop_farm(a), 'wait 3', cmd])
                return
            await self.run_commands(it, name, [cmd])

        async def shutdown(self, it, name, i, yes):
            """bridge shutdown: the game does it step by step by itself, with or without this bot."""
            who = game.who('', time.time()) if name == ALL else name
            s = game.statuses().get(who) or {}
            step = s.get('shutdown') if age(s, time.time()) <= FRESH else None
            if yes:
                await self.run_commands(it, name, ['bridge shutdown cancel' if step else 'bridge shutdown'])
                return
            v = discord.ui.View(timeout=None)
            v.add_item(discord.ui.Button(label='Cancel the shutdown' if step else 'Yes, shut down', style=discord.ButtonStyle.danger, custom_id=cid(name, 'y:' + keys[i])))
            await it.response.send_message('🌙 %s is on the way to bed: %s.' % (who, step) if step else
                                           '%s finishes the fight, warps out, goes to the Mog Garden, and then the game closes. Shut down?' % (who or PC), view=v, ephemeral=True)

        async def leave_farm(self, it, name, i, yes, cmd, what):
            """aa warp (the Warp spell, else the Warp Ring) or aa buy stockup: neither ends a farm by itself."""
            now = time.time()
            s = game.statuses().get(name) or {}
            f, a = farm_info(s, now), s.get('aa') or {}
            pop = bool(f and f['running'] and f['age'] < 90)
            if age(s, now) <= FRESH and (pop or a.get('mode') == 'farm'):
                if not yes:
                    v = discord.ui.View(timeout=None)
                    v.add_item(discord.ui.Button(label='Yes, ' + what, style=discord.ButtonStyle.danger, custom_id=cid(name, 'y:' + keys[i])))
                    await it.response.send_message('%s is farming %s. Stop that and %s?' % (
                        name, many(f['item']) if pop and f.get('item') else farming(a) or 'something', what), view=v, ephemeral=True)
                    return
                await self.run_commands(it, name, [self.stop_farm(a), 'wait 3', cmd])
                return
            await self.run_commands(it, name, [cmd])

        async def disband(self, it, name, i, yes):
            """v1.38.0 (Mark, 01-01 03:22: "when the friend is AFK and a leader of a single party, we can use that to
            drop his party of 1"). Alone: at once. With other players, Trusts or a farm: asks first."""
            now = time.time()
            s = game.statuses().get(name) or {}
            f, a = farm_info(s, now), s.get('aa') or {}
            farm = bool(f and f['running'] and f['age'] < 90) or a.get('mode') == 'farm'
            with_him = s.get('party') or []
            if age(s, now) <= FRESH and not yes and (farm or with_him):
                who = [cfg['nicknames'].get(p.get('name'), p.get('name')) for p in with_him if not p.get('trust')]
                what = ' and '.join((['a farm'] if farm else []) + (['a party with ' + ', '.join('**%s**' % x for x in who)] if who else ['Trusts out'] if with_him else []))
                v = discord.ui.View(timeout=None)
                v.add_item(discord.ui.Button(label='Yes, disband', style=discord.ButtonStyle.danger, custom_id=cid(name, 'y:' + keys[i])))
                await it.response.send_message('**%s** has %s. %sOK?' % (name, what, ('The farm stops. ' if farm else '') + (
                    'The leader breaks up the whole party; anyone else only leaves it. ' if who else 'The Trusts go too. ' if with_him else '')), view=v, ephemeral=True)
                return
            await self.run_commands(it, name, ([self.stop_farm(a), 'wait 3'] if farm else []) + ['aa disband'])

        async def farm_status(self, it, name):
            now = time.time()
            s = game.statuses().get(name)
            if not s:
                await it.response.send_message('No farm to report for %s, kupo.' % name, ephemeral=True)
                return
            f, on, a = farm_info(s, now), age(s, now) <= FRESH, s.get('aa') or {}
            pop = bool(on and f and f['running'] and f['age'] < 90)
            live = pop or bool(on and a.get('mode'))
            t, text = status_block(s, f, on, now, True)
            e = discord.Embed(title=cut(t, 250), colour=0x3BA55D if live else 0x747F8D, description=cut(text, 4000))
            left = abyssea(s, now)
            if live and left is not None:
                e.description += '\n🌀 Abyssea: **%d min** left' % (left // 60)
            if live and pace(s):
                e.description += '\n' + pace(s)
            if not live:
                e.description += '\n\nNot running. **Restart farm** gets it going again, kupo!'
            e.set_footer(text='%s, as of %s' % (name, time.strftime('%H:%M:%S', time.localtime(f['at'] if pop else s.get('updated') or now))))
            await it.response.send_message(embed=e, ephemeral=True)

        async def run_commands(self, it, name, commands, targets_too=False):
            async def no(text):
                await it.response.send_message(text, ephemeral=True)
            if not (self.allowed(it.user.id) or targets_too and it.user.id in self.targets()):
                return await no("You're not on the list for %s." % name)
            if any('{farm}' in c for c in commands):
                farm = self.state['farms'].get(name)
                if not farm:
                    return await no('No farm known for %s yet. Start one with Command…, for example `aa farm Glavoid Shell`.' % name)
                commands = [c.replace('{farm}', farm) for c in commands]
            if any(bad_command(c) for c in commands):
                return await no('One command at a time, without `;`.')
            s = game.statuses().get(name)
            if name != ALL and (not s or age(s, time.time()) > FRESH):
                other = game.who(name, time.time())
                return await no("%s is offline (no word from Bridge for %d s), so nothing was sent.%s" % (
                    name, FRESH, ' %s is on now.' % other if other else ''))
            await it.response.defer(ephemeral=True, thinking=True)
            log.info('%s (%s) -> %s: %s', it.user, it.user.id, name, ' | '.join(commands))
            who = game.who('', time.time()) if name == ALL else name
            if who:
                self.watch.quiet[who] = time.time() + QUIET
            for c in commands:
                f = farm_command(c)
                if f and who and self.state['farms'].get(who) != f:
                    self.state['farms'][who] = f
                    save_json(STATE, self.state)
            sizes = game.outs()
            who = None if name == ALL else name   # for the PC: the one whose answers file grows
            game.send(name, commands)
            start = last = time.time()
            shown = None
            waits = sum(float(m.group(1)) for c in commands for m in [re.match(r'wait\s+([\d.]+)', c)] if m)
            if 'aa update' in commands:   # downloads, then reloads
                waits += 60
            if commands[0].startswith('bridge farm'):   # until AutoAttack is there
                waits += 45
            while time.time() - start < 60 + waits:
                await asyncio.sleep(2)
                if not who:
                    who = next((n for n, z in game.outs().items() if z > sizes.get(n, 0)), None)
                lines = game.out_since(who, sizes.get(who, 0)) if who else []
                if not lines:
                    if time.time() - start > (15 if name != ALL else 45):   # a character change takes a while
                        back = game.withdraw(name, commands)
                        await it.edit_original_response(content='%s: Bridge did not pick it up%s.' % (
                            'Nobody seems to be logged in on %s' % PC if name == ALL else name, ', so I took it back' if back else ' or has not answered'))
                        return
                    continue
                text, more = answer(lines)
                if text != shown:
                    shown, last = text, time.time()
                    await it.edit_original_response(content='**%s**\n```\n%s\n```' % (who, text or 'Sent.'))
                elif more:   # full: the rest is AA's running commentary
                    return
                elif time.time() - last > 22 + waits:
                    return

    return Bot()


def size_text(n):
    return '%.1f GB' % (n / 1e9) if n >= 1e9 else '%d MB' % max(1, round(n / 1e6))


def clean_groups(root, now):
    """What can go, by kind: only by age, and only these places."""
    out = []
    for key, name, days, pat in (('aa', 'AutoAttack backups', 7, 'addons/autoattack/backups/*'), ('gh', 'GardenHelper packet logs', 7, 'addons/GardenHelper/data/event_packets*.log'),
                                 ('logs', 'Chat logs', 60, 'logs/*.log'), ('shots', 'Screenshots', 60, 'screenshots/*')):
        g = {'key': key, 'name': name, 'days': days, 'paths': [], 'size': 0}
        for p in glob.glob(os.path.join(glob.escape(root), *pat.split('/'))):
            try:
                if os.path.islink(p) or now - os.path.getmtime(p) < days * 86400 or key != 'aa' and not os.path.isfile(p):
                    continue
                g['size'] += os.path.getsize(p) if os.path.isfile(p) else sum(os.path.getsize(os.path.join(d, f)) for d, _, l in os.walk(p) for f in l)
                g['paths'].append(p)
            except OSError:
                pass
        out.append(g)
    return out


def recycle(paths):
    """Into the Windows Recycle Bin. How many are still there afterwards."""
    if sys.platform != 'win32':
        return len(paths)
    import ctypes
    from ctypes import wintypes as w

    class Op(ctypes.Structure):
        _pack_ = 1 if ctypes.sizeof(ctypes.c_void_p) == 4 else 8
        _fields_ = [('hwnd', w.HWND), ('func', w.UINT), ('src', ctypes.c_void_p), ('dst', ctypes.c_void_p), ('flags', w.WORD),
                    ('aborted', w.BOOL), ('names', ctypes.c_void_p), ('title', w.LPCWSTR)]
    for i in range(0, len(paths), 200):
        src = ctypes.create_unicode_buffer('\0'.join(os.path.abspath(p) for p in paths[i:i + 200]) + '\0')   # and the one it adds itself
        op = Op(None, 3, ctypes.addressof(src), None, 0x40 | 0x10 | 0x4 | 0x400)   # delete, but undoable; no questions, no windows
        r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if r:
            log.warning('Recycle Bin: Windows says %d', r)
            break
    return sum(os.path.exists(p) for p in paths)


def tidy_files(root, data, keep=5, most=300000, left=100000):
    """v1.33.0: what only grows. Bridge's own copies of itself from before an update: the newest 5 stay; the
    answers, tells and drops: the last part stays. Before the bot runs, so nobody is reading them."""
    n, back = 0, os.path.join(root, 'backups')
    try:
        old = [os.path.join(back, x) for x in os.listdir(back) if re.fullmatch(r'v\d+(\.\d+)+', x)]
    except OSError:
        old = []
    for d in sorted(old, key=lambda d: ver_key(os.path.basename(d)[1:]))[:-keep]:
        shutil.rmtree(d, ignore_errors=True)
        n += not os.path.exists(d)
    for p in glob.glob(os.path.join(data, 'out', '*.txt')) + glob.glob(os.path.join(data, 'tells_*.txt')) + glob.glob(os.path.join(data, 'drops_*.txt')):
        try:
            if os.path.getsize(p) > most:
                with open(p, 'rb') as f:
                    f.seek(-left, 2)
                    s = f.read().split(b'\n', 1)[-1]
                with open(p + '.tmp', 'wb') as f:
                    f.write(s)
                os.replace(p + '.tmp', p)
                n += 1
        except OSError:
            pass
    for x in ['vorseals_*_raw.txt', 'dragons_*_raw.txt', 'bot_dragons_*.json', 'vorseal_pics_off.txt', 'zz_menus.png']:   # written by older versions, read by none
        for p in glob.glob(os.path.join(data, x)):
            try:
                os.remove(p)
                n += 1
            except OSError:
                pass
    return n


def main():
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, 'bot.log'), 'a'):
            pass
    except PermissionError:
        print('Windows does not let the bot write in %s.\nRight-click start_bot.bat and choose "Run as administrator", or give your user write access to the folder.' % DATA)
        sys.exit(EXIT_SETUP)
    fmt = logging.Formatter('%(asctime)s %(message)s', '%m-%d %H:%M:%S')
    from logging.handlers import RotatingFileHandler
    for h in (logging.StreamHandler(), RotatingFileHandler(os.path.join(DATA, 'bot.log'), maxBytes=500000, backupCount=1, encoding='utf-8')):
        h.setFormatter(fmt)
        log.addHandler(h)
        logging.getLogger('discord').addHandler(h)
    log.setLevel(logging.INFO)
    logging.getLogger('discord').setLevel(logging.WARNING)
    if sys.platform == 'win32':
        try:   # real pixels, also with display scaling
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (OSError, AttributeError):
            pass
    lock = socket.socket()
    try:   # one bot per PC
        lock.bind(('127.0.0.1', 47654))
    except OSError:
        print('The Bridge bot is already running on this PC.')
        sys.exit(EXIT_SETUP)
    global PIL_OK
    try:
        import PIL.Image  # noqa: F401
    except ImportError:   # start_bot.bat only knows discord.py
        print('Installing Pillow, for the pictures...')
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--user', '-q', '--disable-pip-version-check', 'pillow>=10.1'])
        importlib.invalidate_caches()
        try:
            import PIL.Image  # noqa: F401
        except ImportError:
            PIL_OK = False
            print(NO_PIL)
    import discord
    discord.VoiceClient.warn_nacl = discord.VoiceClient.warn_dave = False   # no voice, no warnings
    cfg = load_config()
    n = tidy_files(os.path.dirname(os.path.abspath(__file__)), DATA)
    if n:
        log.info('Tidied up: %d old copies and logs.', n)
    bot = make_bot(cfg, Game(DATA))
    log.info('Bridge bot on %s: %s', PC, ', '.join(cfg['characters']) or 'no characters set')
    try:
        bot.run(cfg['token'], log_handler=None)
    except discord.LoginFailure:
        print('Discord refused the token. Run "start_bot.bat setup" and paste a new one.')
        sys.exit(EXIT_SETUP)
    sys.exit(bot.exit_code)


if __name__ == '__main__':
    main()
