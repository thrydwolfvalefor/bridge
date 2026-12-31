"""Bridge: what is still open for each vorseal. Every one of the stats has 11 unlocks: 5 deeds (missions, quests, titles)
and 6 Geas Fete NMs; Rare Enemy and Luck are mixed differently, the 10,000 silt ones are three NMs each.
From BG Wiki (Vorseals), checked on 12-31 against Shadowhammer's quest log and his NM book: it explains each of his tiers.
What is done comes from FindAll's quest log (findAll/questlog/<Name>.lua) and the Register of Deeds. Titles and a few
others can't be looked up; the number of tiers unlocked tells how many of those are done."""
import os
import re

ZI, RU, RE = "Escha - Zi'Tah", "Escha - Ru'Aun", 'Reisenjima'
# the bits of the book of Zi'Tah, as its list goes (0-11 tier 1, 12-15 HELM, 18-23 tier 2, 24-26 tier 3)
ZI_BITS = {'Wepwawet': 0, 'Lustful Lydia': 1, 'Aglaophotis': 2, 'Tangata Manu': 3, 'Vidala': 4, 'Gestalt': 5, 'Angrboda': 6, 'Cunnast': 7, 'Revetaur': 8,
           'Ferrodon': 9, 'Gulltop': 10, 'Vyala': 11, 'Blazewing': 12, 'Bucca / Puca / Alpluachra': 13, 'Pazuzu': 14, 'Wrathare': 15,
           'Ionos': (18, 19), 'Sensual Sandy': (18, 19), 'Nosoi': 20, 'Brittlis': 21, 'Kamohoalii': 22, 'Umdhlebi': 23, 'Fleetstalker': 24, 'Shockmaw': 25, 'Urmahlullu': 26}
# Ru'Aun, from the list of 12-31 (8-10: order not seen; the Heavenly Beasts and Ark Angels: not known)
RU_BITS = {'Bia': 0, 'Ruea': 1, 'Ma': 2, 'Khon': 3, 'Met': 4, 'Khun': 5, 'Wasserspeier': 6, 'Emputa': 7, 'Tenodera': (8, 9, 10), 'Peirithoos': (8, 9, 10), 'Asida': (8, 9, 10),
           'Sava Savanovic': 11, 'Palila': 18, 'Hanbi': 19, 'Yilan': 20, 'Amymone': 21, 'Naphula': 22, 'Kammavaca': 23, 'Pakecet': 24, 'Duke Vepar': 25, "Vir'ava": 26}
BOOKS = {ZI: ZI_BITS, RU: RU_BITS}
# (text, how to look it up). q = quest, any = one of these quests, n / m = mission line done, abys = all of these quests
DEEDS = {
    'def': [("Bastok missions, all", 'n', 'BASTOK', 23), ('Quest: Bonds of Mythril (Crystal War, Bastok)', 'q', 'CRYSTAL_WAR', 59),
            ('Quest: Hypnotic Hospitality (Mog Garden)', 'q', 'OTHER_AREAS', 1049),
            ('One beastman hat quest (A Generous General? and the like)', 'any', 'OTHER_AREAS', (106, 107, 108, 109)), ("Einherjar: Odin's Chamber II", None)],
    'acc': [("San d'Oria missions, all", 'n', 'SANDORIA', 23), ("Quest: Face of the Future (Crystal War, San d'Oria)", 'q', 'CRYSTAL_WAR', 61),
            ("Quest: Fisherman's Heart", 'q', 'OTHER_AREAS', 11), ('A Discerning Eye quests, five times', None), ('Title: Maze Wanderer (bought from Chatnachoq)', None)],
    'atk': [('Windurst missions, all', 'n', 'WINDURST', 23), ("Quest: At Journey's End (Crystal War, Windurst)", 'q', 'CRYSTAL_WAR', 63),
            ('Quest: Cry Not, Caretaker (Mog Garden)', 'q', 'OTHER_AREAS', 203), ('Nyzul Isle Uncharted Area Survey, floor 100', None), ('Title: Chocorookie (chocobo race)', None)],
    'macc': [('Rise of the Zilart missions, all', 'm', 'ZILART', 31), ('A Crystalline Prophecy, all', 'm', 'ACP', 11), ('Title: Expeditionary Trooper', None),
             ('Monstrosity: any species at level 30', None), ('Salvage II: one boss title (Solar Sage, Bolide Baron, Moon Maven, Supernal Savant)', None)],
    'mdef': [('Chains of Promathia missions, all', 'm', 'COP', 850), ("A Moogle Kupo d'Etat, all", 'm', 'AMK', 14),
             ('One Trust quest (any nation)', 'trust'), ('Meeble Burrows: Umagrhk or Melisseus title', None), ('Legend standing in an Adoulin coalition', None)],
    'matk': [('Treasures of Aht Urhgan missions, all', 'm', 'TOAU', 47), ('A Shantotto Ascension, all', 'm', 'ASA', 14), ('Quest: Mirror Images (Adventuring Fellow)', 'q', 'JEUNO', 83),
             ('Quest: To Kill Mocking Birds', 'q', 'JEUNO', 178), ('Title: Illuminator of the 15th Walk (Walk of Echoes)', None)],
    'dex': [('All Abyssea - Altepa quests', 'abys', range(77, 87)), ('An Ark Angel: HM, MR or TT (not sure which)', None)],
    'str': [('All Abyssea - Uleguerand quests', 'abys', range(67, 77)), ('An Ark Angel: HM, MR or TT (not sure which)', None)],
    'int': [('All Abyssea - Grauberg quests', 'abys', range(57, 67)), ('An Ark Angel: HM, MR or TT (not sure which)', None)],
    'rare': [('Wings of the Goddess missions, all', 'm', 'WOTG', 53), ('Seekers of Adoulin missions, all', 'over', 'SOA', 368), ('Rhapsodies: Nary a Cloud in Sight', 'over', 'ROV', 318),
             ('Abyssea quest: Dawn of Death', 'q', 'ABYSSEA', 162), ('Abyssea quest: Tenuous Existence', 'q', 'ABYSSEA', 170),
             ('Limbus titles (Apollyon Razer, Temenos Emancipator)', None), ('Title: Witness to Provenance (Provenance Watcher)', None),
             ('Title: Legendary Legionnaire (Paramount Gallu or Botulus)', None), ('Title: Curator Culler (Tumult Curator, Unity)', None)],
    'luck': [('Rhapsodies: Ring My Bell', 'over', 'ROV', 150), ('Rhapsodies: Uncertain Futures', 'over', 'ROV', 252), ('Titles: Dead Body, Frozen Dead Body and Toxin Tussler, all three', None)],
}
NMS = {
    'def': {ZI: ['Lustful Lydia', 'Cunnast'], RU: ['Emputa', 'Ruea'], RE: ['Golden Kist', 'Selkit']},
    'acc': {ZI: ['Wepwawet', 'Angrboda'], RU: ['Bia', 'Wasserspeier'], RE: ['Crom Dubh', 'Kabandha']},
    'atk': {ZI: ['Aglaophotis', 'Revetaur'], RU: ['Ma', 'Peirithoos'], RE: ['Mauve-wristed Gomberry', 'Sang Buaya']},
    'macc': {ZI: ['Tangata Manu', 'Ferrodon'], RU: ['Asida', 'Khon'], RE: ['Dazzling Dolores', 'Sabotender Royal']},
    'mdef': {ZI: ['Vidala', 'Gulltop'], RU: ['Met', 'Tenodera'], RE: ['Taelmoth', 'Zduhac']},
    'matk': {ZI: ['Gestalt', 'Vyala'], RU: ['Khun', 'Sava Savanovic'], RE: ['Belphegor', 'Oryx']},
    'dex': {ZI: ['Brittlis', 'Ionos', 'Blazewing'], RU: ['Amymone', 'Palila', 'Byakko'], RE: ['Sarsaok', 'Strophadia', 'Teles']},
    'str': {ZI: ['Kamohoalii', 'Sensual Sandy', 'Bucca / Puca / Alpluachra'], RU: ['Hanbi', 'Naphula', 'Genbu'], RE: ['Gajasimha', 'Old Shuck', 'Zerde']},
    'int': {ZI: ['Nosoi', 'Umdhlebi', 'Pazuzu'], RU: ['Kammavaca', 'Yilan', 'Seiryu'], RE: ['Bashmu', 'Ironside', 'Vinipata']},
    'rare': {RU: ['Kirin', 'Warder of Courage']},
    'luck': {ZI: ['Wrathare'], RU: ['Suzaku', 'Ark Angel EV', 'Ark Angel GK'], RE: ['Albumen', 'Erinys', 'Onychophora', 'Schah']},
    'killer': {ZI: ['Shockmaw'], RU: ['Duke Vepar'], RE: ['Yakshi']},
    'null': {ZI: ['Fleetstalker'], RU: ['Pakecet'], RE: ['Maju']},
    'dt': {ZI: ['Urmahlullu'], RU: ["Vir'ava"], RE: ['Neak']},
}
ZONE_ID = {ZI: '288', RU: '289', RE: '291'}
MINE = {'BASTOK', 'SANDORIA', 'WINDURST'}


def quest_log(addons, name):
    """FindAll's quest log of a character: {quests done, nation missions done, where the mission lines are}, or None."""
    try:
        with open(os.path.join(addons, 'findAll', 'questlog', name + '.lua'), encoding='utf-8', errors='replace') as f:
            s = f.read()
    except OSError:
        return None
    def part(k):
        m = re.search(r'\b%s = \{(.*?)\n  \}' % k, s, re.S)
        return m.group(1) if m else ''
    return {'q': {a: bytes.fromhex(h) for a, h in re.findall(r"(\w+) = \{[^}]*?comp = '([0-9A-Fa-f]*)'", part('q'))},
            'n': {a: bytes.fromhex(h) for a, h in re.findall(r"(\w+) = '([0-9A-Fa-f]*)'", part('mcomp'))},
            'm': {a: int(n) for a, n in re.findall(r'(\w+) = (\d+)', part('mcur'))}}


def bit(b, i):
    return None if b is None else i // 8 < len(b) and bool(b[i // 8] >> i % 8 & 1)


def deed(d, log):
    """(done: True / False / None = can't be looked up, what to add to the text)"""
    kind = d[1]
    if kind is None or not log:
        return None, ''
    q = log['q']
    if kind == 'q':
        return bit(q.get(d[2]), d[3]), ''
    if kind == 'any':
        b = q.get(d[2])
        return None if b is None else any(bit(b, i) for i in d[3]), ''
    if kind == 'trust':
        l = [bit(q.get(a), i) for a, i in (('SANDORIA', 119), ('BASTOK', 92), ('WINDURST', 96))]
        return True if any(l) else None if None in l else False, ''
    if kind == 'abys':
        b = q.get('ABYSSEA')
        n = sum(bool(bit(b, i)) for i in d[2])
        return None if b is None else n == len(d[2]), ' (%d of %d done)' % (n, len(d[2]))
    if kind == 'n':
        return bit(log['n'].get(d[2]), d[3]), ''
    at = log['m'].get(d[2])   # a mission line: the number of the one you are on
    if at is None:
        return None, ''
    if at in (999,):
        return True, ''
    if at >= 1000:
        return False, ''
    done = at > d[3] if kind == 'over' else at >= d[3]
    return done, '' if done or d[2] not in ('AMK', 'ASA') else ' (at %d of %d)' % (at, d[3])


def nm_done(zone, nm, books):
    b = books.get(ZONE_ID[zone])
    if b is None:
        return None
    if not b:
        return False   # nothing in that book yet
    i = BOOKS.get(zone, {}).get(nm)
    if i is None:
        return None    # where it stands in that book isn't known yet
    if isinstance(i, tuple):
        l = {bool(b >> x & 1) for x in i}
        return l.pop() if len(l) == 1 else None
    return bool(b >> i & 1)


def still_open(key, unlocked, log, books):
    """What unlocks more of this one: {open: [...], maybe: [...], done: [...], some: how many of maybe are done, or None}.
    Each is (kind, text): 'deed' or the zone of an NM. unlocked = tiers unlocked, or None."""
    items = []
    for d in DEEDS.get(key, ()):
        ok, more = deed(d, log)
        items.append((ok, ('deed', d[0] + (more if not ok else ''))))
    for zone, l in NMS.get(key, {}).items():
        items += [(nm_done(zone, n, books), (zone, n)) for n in l]
    r = {k: [x for ok, x in items if ok is v] for k, v in (('open', False), ('maybe', None), ('done', True))}
    r['some'] = None
    if unlocked is not None:
        left = unlocked - len(r['done'])
        if left <= 0 and r['maybe']:   # all your tiers are explained: these are open too
            r['open'] += r['maybe']
            r['maybe'] = []
        elif left >= len(r['maybe']):
            r['done'] += r['maybe']
            r['maybe'] = []
        else:
            r['some'] = left
    order = ['deed', ZI, RU, RE]
    for k in ('open', 'maybe', 'done'):
        r[k].sort(key=lambda x: order.index(x[0]))
    return r


def text(r):
    """The page of one vorseal."""
    def block(l, mark):
        out, last = [], None
        for kind, t in l:
            if kind == 'deed':
                out.append('%s %s' % (mark, t))
            elif kind == last:
                out[-1] += ', ' + t
            else:
                out.append('%s NM in %s: %s' % (mark, kind, t))
            last = kind
        return out
    l = []
    if r['open']:
        l += ['**Still to do**'] + block(r['open'], '⬜')
    if r['maybe']:
        l += ['', '**Can\'t be looked up**' + (' (%d of these %s done already)' % (r['some'], 'is' if r['some'] == 1 else 'are') if r['some'] else '')] + block(r['maybe'], '❔')
    if r['done']:
        l += ['', '**Done**'] + block(r['done'], '✅')
    return '\n'.join(l).strip()
