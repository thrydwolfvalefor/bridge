"""Bridge: what the Gear page knows beyond what you wear. Plain comparison of three things on this PC:
  - your bags      Bridge/data/bags_<Name>.json, written by Bridge in the game (live)
  - your sets      GearSwap/data/<Name>_<JOB>.lua: every piece of gear named in it
  - the item list  Windower/res/items.lua (jobs, level, slots), res/slips.lua
Augments, ranks and what is on a storage slip come from FindAll's gear log. Nothing here is a guess about
which gear is better; it only says what is where, what no set names, and what a set names but you don't have.
"""
import json
import os
import re

CAN = ('inventory', 'wardrobe', 'wardrobe2', 'wardrobe3', 'wardrobe4', 'wardrobe5', 'wardrobe6', 'wardrobe7', 'wardrobe8')
HOUSE = ('safe', 'safe2', 'storage', 'locker')
LABEL = {'inventory': 'Inventory', 'satchel': 'Satchel', 'sack': 'Sack', 'case': 'Case', 'safe': 'Safe', 'safe2': 'Safe 2', 'storage': 'Storage',
         'locker': 'Locker', 'wardrobe': 'Wardrobe 1', **{'wardrobe%d' % i: 'Wardrobe %d' % i for i in range(2, 9)}}
JOBS = ('WAR', 'MNK', 'WHM', 'BLM', 'RDM', 'THF', 'PLD', 'DRK', 'BST', 'BRD', 'RNG', 'SAM', 'NIN', 'DRG', 'SMN', 'BLU', 'COR', 'PUP', 'DNC', 'SCH', 'GEO', 'RUN')
RARE, EX = 0x8000, 0x4000
HERE = os.path.dirname(os.path.abspath(__file__))
# what other addons put on by name is not "unused"
OTHERS = {'autoattack': ('autoattack.lua', 'aa_party.lua', 'nav.lua', 'aa_config.lua', 'aa_config_defaults.lua'), 'GardenHelper': ('GardenHelper.lua',),
          'MuleLogger': ('MuleLogger.lua',), 'ChocoDigger': ('ChocoDigger.lua',), 'craft': ('craft.lua',), 'Synergy': ('Synergy.lua',)}
TOKEN = re.compile(r'--\[(=*)\[.*?\]\1\]|--[^\n]*|"((?:\\.|[^"\\\n])*)"|\'((?:\\.|[^\'\\\n])*)\'|\[(=*)\[.*?\]\4\]|\b(sets(?:\.\w+|\[[^\]\n]*\])+)\s*=(?!=)', re.S)


def read(path):
    with open(path, 'rb') as f:
        return f.read().decode('utf-8', 'replace')


def strings(text):
    """(string, the set it stands in) for every string of a Lua file that is not in a comment."""
    where = ''
    for m in TOKEN.finditer(text):
        if m.group(5):
            where = re.sub(r'[\[\]"\']+', '.', m.group(5)).replace('..', '.').strip('.')
        else:
            s = m.group(2) if m.group(2) is not None else m.group(3)
            if s:
                yield re.sub(r'\\(.)', r'\1', s), where


class Review:
    def __init__(self, data):
        self.data = data                                            # Bridge/data
        self.addons = os.path.normpath(os.path.join(data, '..', '..'))
        self.items, self.names, self.slips, self.cache = None, {}, {}, {}

    def load(self):
        """id -> gear: name, long, jobs, level, slots, flags."""
        if self.items is not None:
            return bool(self.items)
        res, items = os.path.join(self.addons, '..', 'res'), {}
        try:
            for l in read(os.path.join(res, 'items.lua')).splitlines():
                m = re.search(r'\{id=(\d+),en="((?:[^"\\]|\\.)*)"', l)
                c = m and re.search(r'category="(Armor|Weapon)"', l)
                if not c:
                    continue
                n = {k: int(v) for k, v in re.findall(r'\b(jobs|level|slots|flags|item_level)=(\d+)', l)}
                e = re.search(r'enl="((?:[^"\\]|\\.)*)"', l)
                en = m.group(2).replace('\\"', '"')
                items[int(m.group(1))] = dict(id=int(m.group(1)), name=en, long=(e.group(1).replace('\\"', '"') if e else en).lower(), level=n.get('level', 0), slots=n.get('slots', 0),
                                              flags=n.get('flags', 0), jobs={j for i, j in enumerate(JOBS) if n.get('jobs', 0) >> (i + 1) & 1})
        except OSError:
            return False
        try:
            for l in read(os.path.join(res, 'slips.lua')).splitlines():
                m = re.search(r'\{id=(\d+),.*items=\{([\d,]+)\}', l)
                if m:
                    self.slips.update({int(x): int(m.group(1)) for x in m.group(2).split(',') if x})
        except OSError:
            pass
        for i in items.values():
            for n in {i['name'].lower(), i['long']}:
                self.names.setdefault(n, set()).add(i['id'])
        self.items = items
        return bool(items)

    def cached(self, path, make):
        try:
            st = os.stat(path)
        except OSError:
            return None
        k = st.st_mtime, st.st_size
        if self.cache.get(path, (None,))[0] != k:
            self.cache[path] = k, make(path)
        return self.cache[path][1]

    def job_files(self, name):
        """Job -> GearSwap file of that character."""
        d, res = os.path.join(self.addons, 'GearSwap', 'data'), {}
        for folder in (d, os.path.join(d, name)):
            if os.path.isdir(folder):
                for x in os.listdir(folder):
                    m = re.fullmatch(r'(?:%s_)([A-Za-z]{3})\.lua' % re.escape(name), x, re.I) or (folder != d and re.fullmatch(r'([A-Za-z]{3})\.lua', x))
                    if m and m.group(1).upper() in JOBS:
                        res[m.group(1).upper()] = os.path.join(folder, x)
        return res

    def in_file(self, path):
        """item name (small letters) -> the sets it stands in."""
        def make(p):
            used = {}
            for s, where in strings(read(p)):
                if s.lower() in self.names:
                    used.setdefault(s.lower(), [])
                    if where and where not in used[s.lower()]:
                        used[s.lower()].append(where)
            return used
        return self.cached(path, make) or {}

    def sets(self, name):
        return {j: self.in_file(p) for j, p in sorted(self.job_files(name).items())}

    def other_addons(self):
        res = set()
        for d, files in OTHERS.items():
            for f in files:
                res.update(self.in_file(os.path.join(self.addons, d, f)))
        return res

    def bags(self, name):
        """(the file, id -> {bag: how many}) or None."""
        b = self.cached(os.path.join(self.data, 'bags_%s.json' % name), lambda p: json.loads(read(p)))
        if not b:
            return None
        have = {}
        for bag, t in b['bags'].items():
            for x in str(t.get('items') or '').split(','):
                if ':' in x:
                    i, n = x.split(':')
                    if int(i) in self.items:
                        have.setdefault(int(i), {})[bag] = int(n)
        return b, have

    def log(self, name):
        """FindAll's gear log: id -> [{augments, rank, path, slip}]."""
        def make(p):
            res = {}
            for l in read(p).splitlines():
                m = re.search(r'\bid=(\d+)', l)
                if m:
                    slip, rank, path, aug = re.search(r'bag="slip (\d+)"', l), re.search(r'\brank=(\d+)', l), re.search(r'\bpath="(\w+)"', l), 'augments={' in l
                    res.setdefault(int(m.group(1)), []).append(dict(slip=int(slip.group(1)) if slip else None, rank=int(rank.group(1)) if rank else None, path=path and path.group(1), aug=aug))
            return res
        return self.cached(os.path.join(self.addons, 'findAll', 'gearlog', name + '.lua'), make) or {}

    @staticmethod
    def base(long):
        """'boii mask +2' -> ('boii mask', 2)."""
        m = re.fullmatch(r'(.*?)(?: \+(\d))?', long)
        return m.group(1), int(m.group(2) or 0)

    def better(self, i):
        """The same piece at its highest +, when that is higher than this one."""
        if not self.cache.get('ranks'):
            r = {}
            for x in self.items.values():
                b, n = self.base(x['long'])
                r.setdefault((b, x['slots']), {})[n] = x['id']
            self.cache['ranks'] = r
        b, n = self.base(self.items[i]['long'])
        top = max(self.cache['ranks'].get((b, self.items[i]['slots']), {0: 0}))
        return top if top > n else None

    def look(self, name, worn=()):
        """Everything at once. None and why when something is missing."""
        if not self.load():
            return None, "Windower's item list could not be read."
        b = self.bags(name)
        if not b:
            return None, 'No bags of %s yet. They come about a minute after login, with Bridge v1.21 or newer in the game.' % name
        file, have = b
        sets, log, others = self.sets(name), self.log(name), self.other_addons()
        r = {'at': file.get('at', 0), 'jobs': {}, 'bags': file['bags'], 'levels': file.get('jobs') or {}, 'unused': [], 'maybe': [], 'weapons': [], 'tools': 0}
        used_ids = set()
        for job, used in sets.items():
            j = r['jobs'][job] = {'move': [], 'stow': [], 'missing': [], 'upgrade': []}
            for n, where in sorted(used.items()):
                ids = self.names[n]
                used_ids |= ids
                own = {bag: i for i in ids for bag in have.get(i, {})}
                i = next(iter(own.values()), next(iter(ids)))
                x = {'id': i, 'name': self.items[i]['name'], 'sets': where}
                if any(bag != 'inventory' for bag in own if bag in CAN):
                    pass
                elif 'inventory' in own:
                    j['stow'].append(x)
                elif own:
                    bag = next((g for g in own if g not in HOUSE), next(iter(own)))
                    j['move'].append(dict(x, bag=bag, house=bag in HOUSE, id=own[bag]))
                else:
                    slip = next((e['slip'] for i in ids for e in log.get(i, ()) if e['slip']), None)
                    if slip:
                        j['move'].append(dict(x, bag='slip %02d' % slip, house=True, slip=True))
                        continue
                    b_, rank = self.base(self.items[i]['long'])
                    other = [self.items[k]['name'] for k in have if self.base(self.items[k]['long'])[0] == b_ and self.items[k]['slots'] == self.items[i]['slots']]
                    j['missing'].append(dict(x, instead=other[0] if other else None))
        slipped = {i for i, l in log.items() if any(e['slip'] for e in l)}
        for i, where in have.items():
            x = self.items[i]
            both = {x['name'].lower(), x['long']}
            top = self.better(i)
            for job, used in sets.items():
                if top and job in x['jobs'] and (len(x['jobs']) == 1 or both & set(used)):
                    r['jobs'][job]['upgrade'].append({'id': i, 'name': x['name'], 'now': self.base(x['long'])[1], 'top': top, 'used': bool(both & set(used))})
            if i in used_ids or i in worn or both & others:
                continue
            if x['level'] <= 1:   # costumes, crafting and gathering clothes
                r['tools'] += 1
                continue
            e = {'id': i, 'name': x['name'], 'bags': sorted(where), 'n': sum(where.values()), 'rare': bool(x['flags'] & (RARE | EX)), 'slip': self.slips.get(i),
                 'aug': any(l['aug'] for l in log.get(i, ())), 'top': top if len(x['jobs']) == 1 else None}
            e['for'] = sorted(k for k in x['jobs'] - set(sets) if int(r['levels'].get(k) or 0) >= max(1, x['level']))
            # GearSwap files hardly ever name the weapon in your hand, and it can be a trial weapon
            (r['weapons'] if x['slots'] & 7 else r['maybe'] if e['for'] else r['unused']).append(e)
        for l in (r['unused'], r['maybe'], r['weapons']):
            l.sort(key=lambda e: (e['bags'][0] not in CAN, e['bags'][0], e['name']))
        r['slipped'] = len(slipped)
        return r, None

    def next(self, name, job):
        """What to farm next (farm_next.json, written by hand): (date, [open], [names you have by now]).
        Each open one gets 'have': [(label, how many you have, how many it takes)]."""
        plan = (self.cached(os.path.join(HERE, 'farm_next.json'), lambda p: json.loads(read(p) or '{}')) or {}).get(name, {}).get(job)
        if not plan or not self.load() or not self.bags(name):
            return None
        file, have = self.bags(name)
        count = {}
        for b in file['bags'].values():
            for x in str(b.get('items') or '').split(','):
                i, _, n = x.partition(':')
                if i.isdigit():
                    count[int(i)] = count.get(int(i), 0) + int(n or 1)
        cur = self.cached(os.path.join(self.addons, 'findAll', 'currlog', name + '.lua'),
                          lambda p: {k: int(v) for k, v in re.findall(r'\["([^"]+)"\] = (\d+)', read(p) or '')}) or {}
        try:
            cur = dict(cur, Gil=json.loads(read(os.path.join(self.data, 'status', name + '.json')) or '{}').get('gil') or 0)
        except ValueError:
            pass
        todo, done = [], []
        for x in plan['list']:
            ids = {x['id']} if x.get('id') else self.names.get(x['get'].lower(), set())
            if any(i in have for i in ids) or any(self.log(name).get(i) for i in ids):
                done.append(x['get'])
                continue
            got = []
            for kind, key, n in x.get('need', ()):
                v = count.get(self.item_id(key), 0) if kind == 'item' else cur.get(key)
                if v is not None:
                    got.append((key, v, n))
            todo.append(dict(x, have=got))
        return plan['at'], todo, done

    def item_id(self, en):
        ids = self.cache.setdefault('ids', {})
        if en not in ids:
            m = re.search(r'\[(\d+)\] = \{id=\d+,en="%s"' % re.escape(en), read(os.path.join(self.addons, '..', 'res', 'items.lua')) or '')
            ids[en] = int(m.group(1)) if m else 0
        return ids[en]

    def in_reach(self, name):
        """For the alert: (set pieces that can be worn, those that can't: id -> bag)."""
        if not self.load() or not self.bags(name):
            return None
        have, ok, bad = self.bags(name)[1], set(), {}
        for used in self.sets(name).values():
            for n in used:
                own = {bag: i for i in self.names[n] for bag in have.get(i, {})}
                if any(bag in CAN for bag in own):
                    ok.add(n)
                elif own:
                    bag = next(iter(own))
                    bad[n] = own[bag], bag
        return ok, bad
