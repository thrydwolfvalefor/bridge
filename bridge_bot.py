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
import json
import logging
import os
import platform
import re
import socket
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
CONFIG = os.path.join(DATA, 'bot_config.json')
PC = re.sub(r'[^A-Za-z0-9-]', '', platform.node())[:24] or 'pc'
STATE = os.path.join(DATA, 'bot_state_%s.json' % PC)

FRESH = 30          # s: a status file older than this = the character is offline
OFFLINE_ALERT = 180  # s without a status before the offline alert
FARM_STALE = 180    # s without a farm line before "AA stopped reporting"
QUIET = 300         # s without alerts for a character after a command from Discord
EXIT_SETUP, EXIT_RESTART = 3, 75

# "farm": "di" starts the Domain Invasion farm (asks first when another farm is running).
# {farm} = the last farm AA reported (or the last "aa farm ..." sent from Discord).
# "show": "farm" / "party" answer from the status files without sending anything to the game.
# "confirm": asks first. "edit": opens the command box with the text filled in.
# Your own list: "buttons" in bot_config.json (it replaces this one; 24 at most).
BUTTONS = [
    {'label': 'Farm DI', 'style': 'green', 'farm': 'di'},
    {'label': 'Farm status', 'style': 'blue', 'show': 'farm'},
    {'label': 'Restart farm', 'style': 'green', 'commands': ['lua r autoattack', 'wait 8', 'aa farm {farm}']},
    {'label': 'Reload AA', 'style': 'grey', 'commands': ['lua r autoattack']},
    {'label': 'Stop AA', 'style': 'red', 'commands': ['aa stop']},
    {'label': 'GH full', 'style': 'grey', 'commands': ['gh full']},
    {'label': 'ML smart', 'style': 'grey', 'commands': ['ml smart'], 'confirm': True},
    {'label': 'ML login', 'style': 'grey', 'edit': 'ml login '},
    {'label': 'Party & buffs', 'style': 'grey', 'show': 'party'},
]
DEFAULTS = {
    'token': '', 'channel': 'ffxi-bridge', 'characters': [],
    'allowed_users': [],    # Discord user IDs that may press buttons, besides the bot's owner
    'owner_allowed': True,  # the bot's owner may press buttons / gets the alerts
    'alerts': True, 'alerts_off': [],   # kinds you don't want: start, item, idle, gone, back, dead, full, stop,
                                          # visitant
    'alert_users': [],  # IDs that get alerts by DM (empty: the bot's owner)
    'summary': '08:00',     # the morning summary DM: when, on this PC's clock ('' = none)
    'log_folders': [],      # more folders with Windower chat logs, for the dragon totals
    'show_gil': False, 'card_seconds': 15, 'buttons': None,
}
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
        self.data, self.last = data, {}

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

    def _p(self, sub, name):
        return os.path.join(self.data, sub, name + '.txt')

    def out_size(self, name):
        try:
            return os.path.getsize(self._p('out', name))
        except OSError:
            return 0

    def out_since(self, name, pos):
        try:
            with open(self._p('out', name), 'rb') as f:
                f.seek(pos)
                return decode(f.read()).splitlines()
        except OSError:
            return []

    def send(self, name, commands):
        os.makedirs(os.path.join(self.data, 'inbox'), exist_ok=True)
        with open(self._p('inbox', name), 'a', newline='\n', encoding='utf-8') as f:
            f.write('\n'.join(commands) + '\n')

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
            with open(p, encoding='utf-8', newline='') as f:
                s = f.read()
            if block not in s:
                return False
            with open(p, 'w', newline='\n', encoding='utf-8') as f:
                f.write(s.replace(block, '', 1))
            return True
        except OSError:
            return False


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

    def find(rx):
        return next((x for x in (re.search(rx, l) for l in text) if x), None)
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
    return f


def minutes(x):
    """AA's '1h05m' / '26m' as minutes."""
    m = re.fullmatch(r'(?:(\d+)h)?(\d+)m', x)
    return int(m.group(1) or 0) * 60 + int(m.group(2)) if m else 0


def first_up(x):
    return x[:1].upper() + x[1:]


def farm_text(f, full=False):
    """The farm in a few lines (Discord markdown): on the card, and longer for Farm status."""
    if not f.get('item'):   # AA's wording changed, or a farm of another kind
        return '\n'.join(f['lines'])[:300]
    total = max(1, f['total'])
    pct = f['done'] * 100 // total
    n = (pct + 5) // 10
    out = ['🟩' * n + '⬛' * (10 - n) + ' **%d%%**' % pct]
    live = f['running'] and f['age'] < 90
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
    return '\n'.join(out)


def place(s):
    return str(s.get('zone')).replace(' - ', ' ')


def many(item):
    return item if re.search(r'(s|x|ch|sh)$', item) else item + 's'


DI = ('di', 'bead', 'beads')


def farming(a):
    """The name of an aa farm that isn't a pop-item farm."""
    w = str(a.get('what') or '')
    return 'Domain Invasion' if w.lower() in DI else w


def farm_title(f):
    if not f.get('item'):
        return 'Farming'
    have = ' (currently %d%s)' % (f['have'], ' of %d' % f['want'] if f.get('want') else '') if 'have' in f else ''
    return 'Farming %s%s' % (many(f['item']), have)


def status_block(s, f, on, now, full=False, dragons=None):
    """(title, text) of what the character is up to: 'Status: Farming Glavoid Shells (currently 16)'."""
    a = s.get('aa') or {}
    if on and f and f['running'] and f['age'] < 90:
        return '🌾 Status: ' + farm_title(f), farm_text(f, full)
    since = 'Started <t:%d:R>' % (a.get('since') or 0)
    if on and a.get('mode') == 'farm':
        t, out = '🌾 Status: Farming ' + farming(a), []
        if a.get('beads') is not None:
            t += ' ({:,} beads)'.format(a['beads'])
            out.append('🐉 **%d** dragon%s · **%s** beads/hr' % (a.get('dragons', 0), '' if a.get('dragons') == 1 else 's', short(a.get('per_hour'))))
        if a.get('note'):
            out.append('💬 ' + first_up(a['note']))
        if dragons and farming(a) == 'Domain Invasion':
            out.append(dragons)
        return t, '\n'.join(out + [since])
    if on and a.get('mode') and s.get('idle', 0) < 300:
        w = a.get('what')
        return '⚔️ Status: ' + doing(a).replace('aa ', 'AA ') + (' ' + w if w and w.startswith('with ') else ''), (
            'Hunting %s\n' % w if w and not w.startswith('with ') else '') + since
    if f and f['lines']:
        return '⏹️ Status: Not farming', 'Last: %s\n%s' % (farm_title(f).replace('Farming ', '').replace('(currently', '(had'), farm_text(dict(f, running=False), full))
    return '⏹️ Status: Not farming', 'Nothing is running.'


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


class Dragons:
    """Domain Invasion dragons each character was rewarded for, counted from Windower's chat logs
    (logs/<Name>_<date>.log). A kill is an "Overall evaluation" followed by escha beads. What a
    file held is kept, so the totals survive the file being deleted."""
    NAMES = {b"Zi'Tah": 'Azi Dahaka', b"Ru'Aun": 'Naga Raja', b'Reisenjima': 'Quetzalcoatl'}
    RX = re.compile(rb"=== Area: (?P<zone>[^\n]{0,60})|defeats[^A-Za-z\n]{1,6}(?P<dragon>Azi Dahaka|Naga Raja|Quetzalcoatl)\."
                    rb"|(?P<eval>Overall evaluation:)|You obtain[^A-Za-z\d\n]{1,6}(?P<beads>\d+)[^A-Za-z\n]{1,6}escha beads")
    NEAR = 8000   # bytes between the evaluation, the kill and the beads

    def __init__(self, folders, path):
        self.folders, self.path = folders, path
        try:
            self.files = load_json(path, {})
        except ValueError:
            self.files = {}

    def count(self, data):
        n, zone, dragon, at, ev = {}, None, None, -10 ** 9, -10 ** 9
        for m in self.RX.finditer(data):
            if m.group('zone') is not None:
                zone = next((d for z, d in self.NAMES.items() if z in m.group('zone')), None)
            elif m.group('dragon'):
                dragon, at = m.group('dragon').decode(), m.start()
            elif m.group('eval'):
                ev = m.start()
            elif m.start() - ev < self.NEAR:
                d = dragon if m.start() - at < self.NEAR else zone or 'Unknown'
                e = n.setdefault(d, [0, 0])
                e[0] += 1
                e[1] += int(m.group('beads'))
                ev = -10 ** 9
        return n

    def scan(self, names):   # in a thread: the first time reads every log
        new = False
        for folder in self.folders:
            for fn in (os.listdir(folder) if os.path.isdir(folder) else ()):
                m = re.match(r'([A-Za-z]+)_.*\.log$', fn)
                if not m or m.group(1) not in names:
                    continue
                p = os.path.join(folder, fn)
                try:
                    size = os.path.getsize(p)
                    old = self.files.get(p)
                    if old and old['size'] == size:
                        continue
                    with open(p, 'rb') as f:
                        self.files[p] = {'name': m.group(1), 'size': size, 'n': self.count(f.read())}
                    new = True
                except OSError:
                    pass
        if new:
            save_json(self.path, self.files)

    def text(self, name):
        n = Counter()
        beads = 0
        for f in list(self.files.values()):
            if f['name'] == name:
                for d, (k, b) in f['n'].items():
                    n[d] += k
                    beads += b
        if not n:
            return None
        parts = ['%s **%d**' % (d, n[d]) for d in list(self.NAMES.values()) + ['Unknown'] if n[d] or d != 'Unknown']
        return '🏆 All time: **%d** dragons, %s beads\n%s' % (sum(n.values()), '{:,}'.format(beads), ' · '.join(parts))


class Ledger:
    """What each character did, by the hour, for the morning summary."""

    def __init__(self, state):
        self.hours, self.last = state.setdefault('hours', {}), state.setdefault('last', {})
        self.dirty = False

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


def party_line(party):
    near = [p for p in party if not p.get('away')]
    hurt = ['%s %s' % (p.get('name'), '💀' if not p.get('hpp') else '%s%%' % p['hpp']) for p in near if (p.get('hpp') or 0) < 75]
    ok, away = len(near) - len(hurt), len(party) - len(near)
    if hurt:
        out = '🩹 ' + ', '.join(hurt) + ('\n%d other%s healthy' % (ok, '' if ok == 1 else 's') if ok else '')
    else:
        out = '💚 ' + ('All %d healthy' % ok if ok > 1 else '%s healthy' % near[0].get('name') if ok else 'Nobody here')
    return out + ('\n%d in another zone' % away if away else '')


def doing(a):
    return {'fight': 'aa fight', 'pull': 'aa pull', 'assist': 'aa assist', 'farm': 'aa farm'}.get(a.get('mode'), 'AutoAttack')


class Watcher:
    """Turns the statuses into alerts. Each alert comes once, until the state clears."""
    IDLE, ITEM_GAP = 300, 600

    def __init__(self, off=()):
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
            if kind not in self.off and (always or now >= self.quiet.get(n, 0)):
                res.append(text)

        def flag(kind, cond, text):
            if cond and not fl.get(kind):
                say(kind, text)
                fl['told_' + kind] = True
            fl[kind] = bool(cond)
        gone = now - self.seen[n] > OFFLINE_ALERT
        # another character logged in since: a character change, not a crash
        swapped = any(o != n and now - t <= FRESH and self.first.get(o, 0) > self.seen[n] for o, t in self.seen.items())
        flag('gone', gone and not swapped, '💤 **%s** vanished from %s %d min ago! The game closed, crashed or logged out, kupo.' % (
            n, zone, (now - self.seen[n]) // 60))
        if age(s, now) > FRESH:
            return
        if fl.pop('told_gone', None):
            say('back', '👋 **%s** is back, in %s. Welcome home, kupo!' % (n, zone), True)
        flag('dead', s.get('status') == 'dead', '💀 **%s** has fallen in %s, kupo!' % (n, zone))
        m = re.match(r'(\d+)/(\d+)$', str(s.get('inventory')))
        flag('full', m and int(m.group(2)) > 0 and int(m.group(1)) >= int(m.group(2)), "🎒 **%s**'s bags are stuffed (%s), kupo!" % (n, s.get('inventory')))
        left = abyssea(s, now)
        flag('visitant', left is not None and left < 600, '🌀 **%s** has only %d min left in %s, kupo!' % (n, (left or 0) // 60, zone))
        if pace(s) and s.get('idle', 0) < 60:
            fl['pace'] = pace(s)
        tail = '\n' + fl['pace'] if fl.get('pace') else ''

        # farms (AA's farm status)
        f = farm_info(s, now)
        live = bool(f and f['running'] and f['age'] < 90)
        item = f.get('item') if f else None
        name = '%s farm' % item if item else 'farm'
        have = f.get('have') if f else None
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
                n, name, ' (%d so far)' % have if have is not None else '') + tail)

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
                say('start', ('🐉 **%s** started %s, in %s now. Good hunting, kupo!' if a['mode'] == 'farm' else
                              '⚔️ **%s** started %s in %s. Let the EP flow, kupo!') % (n, txt[:200], zone), True)
            fl.update(aa=key, aa_last=a.get('since'), beads=a.get('beads') or 0)
        elif fl.get('aa') and (idle or not key):
            say('idle' if idle else 'stop', ('⏸️ **%s** has had nothing to fight for 5 min (%s), kupo!' if idle else "🛑 **%s**'s %s has stopped, kupo!") % (
                n, doing({'mode': fl['aa'][0]})) + tail)
            fl['aa'] = None
        if fl.get('aa') and (a.get('beads') or 0) > fl.get('beads', 0):
            say('item', '✨ **%s** earned {:,} escha beads: {:,} from %d dragon%s so far, kupo!'.format(a['beads'] - fl['beads'], a['beads']) % (n, a.get('dragons') or 1, '' if (a.get('dragons') or 1) == 1 else 's'), True)
            fl['beads'] = a['beads']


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
    c = input('Characters on this PC to always show, with commas [%s]: ' % ', '.join(cur)).strip()
    cfg['characters'] = [x.strip().capitalize() for x in c.split(',') if x.strip()] if c else cur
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
    import discord

    buttons = (cfg.get('buttons') or BUTTONS)[:24]
    styles = {'green': discord.ButtonStyle.success, 'red': discord.ButtonStyle.danger, 'blue': discord.ButtonStyle.primary}
    none = discord.AllowedMentions.none()
    dragons = Dragons([os.path.join(game.data, '..', '..', '..', 'logs')] + list(cfg['log_folders']), os.path.join(game.data, 'bot_dragons_%s.json' % PC))

    def cut(s, n):
        return s if len(s) <= n else s[:n - 1] + '…'

    def card(name, s, now):
        s = s or {}
        on = bool(s) and age(s, now) <= FRESH
        dead = s.get('status') == 'dead'
        col = 0x747F8D if not on else 0xD83C3E if dead else 0x3BA55D
        e = discord.Embed(title=' · '.join(filter(None, (name, s.get('job')))), colour=col)
        e.set_footer(text=PC)
        if not s:
            e.description = 'Not seen yet, kupo.'
            return e
        act = s.get('activity') or {'engaged': 'fighting', 'idle': 'standing', 'event': 'talking', 'mount': 'riding', 'chocobo': 'riding'}.get(s.get('status'), str(s.get('status')))
        icon = {'fighting': '⚔️', 'dead': '💀', 'resting': '🏕️', 'riding': '🐤', 'talking': '💬', 'walking': '🚶'}.get(act, '🧍')
        if on:
            d = ['%s **%s** - %s' % (icon, first_up(act), place(s))]
            left = abyssea(s, now)
            if left is not None:
                d.append('🌀 Abyssea: **%d min** left (until <t:%d:t>)' % (left // 60, s['visitant_end']))
            v = '❤️ %s%%' % s.get('hpp')
            if s.get('max_mp'):
                v += '  💧 %s%%' % s.get('mpp')
            d.append(v + '  ⚡ %s TP' % s.get('tp'))
            t = s.get('target')
            if t and act == 'fighting' and t.get('name') != name:
                d.append('🎯 %s, %s%%' % (t.get('name'), t.get('hpp')))
        else:
            d = ['💤 **Offline** - last in %s' % place(s)]
        if on and pace(s):
            d.append(pace(s))
        e.description = '\n'.join(d + ['Updated <t:%d:R>' % int(s.get('updated') or 0)])
        f = farm_info(s, now)
        t, text = status_block(s, f, on, now, dragons=dragons.text(name))
        e.add_field(name=cut(t, 250), value=cut(text, 1000), inline=False)
        if not on:
            return e
        bag = '🎒 %s\nPrism Powder %s\nSilent Oil %s' % (s.get('inventory'), s.get('prism_powder'), s.get('silent_oil'))
        if cfg['show_gil']:
            bag += '\nGil {:,}'.format(int(s.get('gil') or 0))
        e.add_field(name='Bags', value=bag)
        if s.get('party'):
            e.add_field(name='Party', value=cut(party_line(s['party']), 1000))
        return e

    def cid(name, act):
        return 'bridge|%s|%s|%s' % (PC, name, act)

    def controls(name):
        v = discord.ui.View(timeout=None)
        for i, b in enumerate(buttons):
            v.add_item(discord.ui.Button(label=b['label'][:80], style=styles.get(b.get('style'), discord.ButtonStyle.secondary),
                                         custom_id=cid(name, str(i)), row=i // 5))
        v.add_item(discord.ui.Button(label='Command…', custom_id=cid(name, 'cmd'), row=len(buttons) // 5))
        return v

    class CommandBox(discord.ui.Modal):
        def __init__(self, bot, name, text=''):
            super().__init__(title=cut('Command for ' + name, 45), timeout=600)
            self.bot, self.name = bot, name
            self.box = discord.ui.TextInput(label='Without the //', default=text or None, max_length=200,
                                            placeholder='aa farm Glavoid Shell 50')
            self.add_item(self.box)

        async def on_submit(self, it):
            await self.bot.run_commands(it, self.name, [game.typed(self.box.value)])

    class Bot(discord.Client):
        def __init__(self):
            super().__init__(intents=discord.Intents(guilds=True), allowed_mentions=none)
            self.state = {'cards': {}, 'farms': {}}
            try:
                self.state.update(load_json(STATE, {}))
            except ValueError:
                pass
            self.watch, self.owners, self.shown = Watcher(cfg['alerts_off']), set(), {}
            self.chan, self.said, self.next_cards = None, None, 0
            self.ledger, self.next_scan, self.next_save, self.scanning = Ledger(self.state), 0, 0, None
            self.mtime = os.path.getmtime(__file__)
            self.exit_code = 0

        async def setup_hook(self):
            app = await self.application_info()
            self.owners = {m.id for m in app.team.members} if app.team else {app.owner.id}
            self.invite = discord.utils.oauth_url(app.id, scopes=('bot',), permissions=discord.Permissions(
                view_channel=True, send_messages=True, embed_links=True, read_message_history=True))
            self.job = asyncio.create_task(self.loop_())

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

        async def loop_(self):
            await self.wait_until_ready()
            while not self.is_closed():
                try:
                    await self.tick(time.time())
                except (discord.HTTPException, OSError, asyncio.TimeoutError) as e:
                    log.warning('%s: %s', type(e).__name__, e)
                except Exception:
                    log.exception('tick')
                if self.updated():
                    log.info('bridge_bot.py was updated: restarting.')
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
            await self.keep_books(st, now)
            if cfg['alerts']:
                for text in self.watch.step(st, cfg['characters'], now):
                    await self.alert(text)
            if now < self.next_cards:
                return
            self.next_cards = now + max(10, int(cfg['card_seconds']))
            self.chan = self.find_channel()
            if not self.chan:
                return
            if self.state.get('channel') != self.chan.id:
                self.state['channel'], self.state['cards'] = self.chan.id, {}
            for n in cfg['characters']:
                await self.show(n, n, st.get(n), now)
            # one more card for whoever else is on (a mule during //ml smart)
            others = [s for n, s in st.items() if n not in cfg['characters'] and age(s, now) <= FRESH]
            if others:
                s = max(others, key=lambda x: x['updated'])
                await self.show('*', s['name'], s, now)
            elif self.state['cards'].get('*'):
                await self.drop('*')

        async def keep_books(self, st, now):
            for n in cfg['characters']:
                if n in st and age(st[n], now) <= FRESH:
                    self.ledger.see(n, st[n], farm_info(st[n], now), now)
            if self.ledger.dirty and now >= self.next_save:
                self.next_save, self.ledger.dirty = now + 60, False
                save_json(STATE, self.state)
            if now >= self.next_scan and (self.scanning is None or self.scanning.done()):
                self.next_scan = now + 300
                self.scanning = asyncio.create_task(asyncio.to_thread(dragons.scan, set(cfg['characters'])))
            m = re.fullmatch(r'(\d\d?):(\d\d)', str(cfg['summary'] or ''))
            t = time.localtime(now)
            if m and 0 <= t.tm_hour * 60 + t.tm_min - int(m.group(1)) * 60 - int(m.group(2)) < 240:
                day = time.strftime('%Y-%m-%d', t)
                if self.state.get('summary_day') != day:
                    self.state['summary_day'] = day
                    save_json(STATE, self.state)
                    text = self.ledger.summary(cfg['characters'], now)
                    if text:
                        await self.alert(text[:1900])

        async def show(self, slot, name, s, now):
            e = card(name, s, now)
            d = e.to_dict()
            mid = self.state['cards'].get(slot)
            if mid and self.shown.get(slot) == d:
                return
            if mid:
                try:
                    await self.chan.get_partial_message(mid).edit(embed=e, view=controls(name))
                    self.shown[slot] = d
                    return
                except discord.NotFound:
                    pass
            m = await self.chan.send(embed=e, view=controls(name), silent=True)
            self.state['cards'][slot], self.shown[slot] = m.id, d
            save_json(STATE, self.state)

        async def drop(self, slot):
            mid = self.state['cards'].pop(slot)
            self.shown.pop(slot, None)
            save_json(STATE, self.state)
            try:
                await self.chan.get_partial_message(mid).delete()
            except discord.NotFound:
                pass

        async def alert(self, text):
            log.info('ALERT %s', text)
            for uid in {int(x) for x in cfg['alert_users']} or (self.owners if cfg['owner_allowed'] else set()):
                try:
                    await (self.get_user(uid) or await self.fetch_user(uid)).send(text)
                except discord.HTTPException as e:
                    log.warning('alert to %s not delivered: %s', uid, e)

        async def on_interaction(self, it):
            if it.type is not discord.InteractionType.component:
                return
            p = str((it.data or {}).get('custom_id')).split('|')
            if len(p) != 4 or p[0] != 'bridge' or p[1] != PC:
                return   # another PC's card
            name, act = p[2], p[3]
            try:
                if not self.allowed(it.user.id):
                    log.info('REFUSED %s (%s) on %s', it.user, it.user.id, name)
                    await it.response.send_message("You're not on the list for %s. Its owner can add your user ID: `%d`" % (name, it.user.id), ephemeral=True)
                elif act == 'cmd':
                    await it.response.send_modal(CommandBox(self, name))
                else:
                    yes = act.startswith('y')
                    i = int(act.lstrip('y'))
                    if i >= len(buttons):
                        await it.response.send_message('That button is from an older version.', ephemeral=True)
                        return
                    b = buttons[i]
                    if b.get('show') == 'farm':
                        await self.farm_status(it, name)
                    elif b.get('show') == 'party':
                        await self.party_status(it, name)
                    elif b.get('farm') == 'di':
                        await self.farm_di(it, name, i, yes)
                    elif b.get('edit'):
                        await it.response.send_modal(CommandBox(self, name, b['edit']))
                    elif b.get('confirm') and not yes:
                        v = discord.ui.View(timeout=None)
                        v.add_item(discord.ui.Button(label='Yes, ' + b['label'], style=discord.ButtonStyle.danger, custom_id=cid(name, 'y%d' % i)))
                        await it.response.send_message('%s on %s? This can log the character out.' % (b['label'], name), view=v, ephemeral=True)
                    else:
                        await self.run_commands(it, name, b['commands'])
            except discord.HTTPException as e:
                log.warning('button: %s', e)

        async def party_status(self, it, name):
            s = game.statuses().get(name) or {}
            e = discord.Embed(title='%s - party & buffs' % name, colour=0x3BA55D)
            rows = ['**%s** %s' % (p.get('name'), '(another zone)' if p.get('away') else '💀' if not p.get('hpp') else
                                   '❤️ %s%%  💧 %s%%  ⚡ %s' % (p['hpp'], p.get('mpp'), p.get('tp'))) for p in s.get('party') or []]
            e.add_field(name='Party', value=cut('\n'.join(rows) or 'Nobody else.', 1000), inline=False)
            b = Counter(map(str, s.get('buffs') or []))
            e.add_field(name='Buffs', value=cut(', '.join(k if n == 1 else '%s x%d' % (k, n) for k, n in b.items()) or 'None.', 1000), inline=False)
            e.set_footer(text='as of ' + time.strftime('%H:%M:%S', time.localtime(s.get('updated') or 0)))
            await it.response.send_message(embed=e, ephemeral=True)

        async def farm_di(self, it, name, i, yes):
            now, cmd = time.time(), 'aa farm beads'
            s = game.statuses().get(name) or {}
            f, a = farm_info(s, now), s.get('aa') or {}
            pop = bool(f and f['running'] and f['age'] < 90)
            if age(s, now) <= FRESH and (pop or a.get('mode') == 'farm'):
                if not pop and farming(a) == 'Domain Invasion':
                    await it.response.send_message('%s is on the Domain Invasion farm already, kupo.' % name, ephemeral=True)
                    return
                if not yes:
                    v = discord.ui.View(timeout=None)
                    v.add_item(discord.ui.Button(label='Yes, switch to DI', style=discord.ButtonStyle.danger, custom_id=cid(name, 'y%d' % i)))
                    await it.response.send_message('%s is farming %s. Stop that and farm Domain Invasion?' % (
                        name, many(f['item']) if pop and f.get('item') else farming(a) or 'something'), view=v, ephemeral=True)
                    return
                await self.run_commands(it, name, ['aa farm stop', 'wait 3', cmd])
                return
            await self.run_commands(it, name, [cmd])

        async def farm_status(self, it, name):
            now = time.time()
            s = game.statuses().get(name)
            if not s:
                await it.response.send_message('No farm to report for %s, kupo.' % name, ephemeral=True)
                return
            f, on, a = farm_info(s, now), age(s, now) <= FRESH, s.get('aa') or {}
            pop = bool(on and f and f['running'] and f['age'] < 90)
            live = pop or bool(on and a.get('mode'))
            all_time = dragons.text(name)
            t, text = status_block(s, f, on, now, True, all_time)
            if all_time and all_time not in text:
                text += '\n\n🐉 Domain Invasion\n' + all_time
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

        async def run_commands(self, it, name, commands):
            async def no(text):
                await it.response.send_message(text, ephemeral=True)
            if not self.allowed(it.user.id):
                return await no("You're not on the list for %s." % name)
            if any('{farm}' in c for c in commands):
                farm = self.state['farms'].get(name)
                if not farm:
                    return await no('No farm known for %s yet. Start one with Command…, for example `aa farm Glavoid Shell`.' % name)
                commands = [c.replace('{farm}', farm) for c in commands]
            if any(bad_command(c) for c in commands):
                return await no('One command at a time, without `;`.')
            s = game.statuses().get(name)
            if not s or age(s, time.time()) > FRESH:
                return await no("%s is offline (no word from Bridge for %d s), so nothing was sent." % (name, FRESH))
            await it.response.defer(ephemeral=True, thinking=True)
            log.info('%s (%s) -> %s: %s', it.user, it.user.id, name, ' | '.join(commands))
            self.watch.quiet[name] = time.time() + QUIET
            for c in commands:
                f = farm_command(c)
                if f and self.state['farms'].get(name) != f:
                    self.state['farms'][name] = f
                    save_json(STATE, self.state)
            pos = game.out_size(name)
            game.send(name, commands)
            start = last = time.time()
            shown = None
            waits = sum(float(m.group(1)) for c in commands for m in [re.match(r'wait\s+([\d.]+)', c)] if m)
            while time.time() - start < 60 + waits:
                await asyncio.sleep(2)
                lines = game.out_since(name, pos)
                if not lines:
                    if time.time() - start > 15:
                        back = game.withdraw(name, commands)
                        await it.edit_original_response(content='%s: Bridge did not pick it up%s.' % (
                            name, ', so I took it back' if back else ' or has not answered'))
                        return
                    continue
                text, more = answer(lines)
                if text != shown:
                    shown, last = text, time.time()
                    await it.edit_original_response(content='**%s**\n```\n%s\n```' % (name, text or 'Sent.'))
                elif more:   # full: the rest is AA's running commentary
                    return
                elif time.time() - last > 22 + waits:
                    return

    return Bot()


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
    lock = socket.socket()
    try:   # one bot per PC
        lock.bind(('127.0.0.1', 47654))
    except OSError:
        print('The Bridge bot is already running on this PC.')
        sys.exit(EXIT_SETUP)
    import discord
    discord.VoiceClient.warn_nacl = discord.VoiceClient.warn_dave = False   # no voice, no warnings
    cfg = load_config()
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
