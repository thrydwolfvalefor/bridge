"""Writes item_notes.txt: for each item a verdict (K keep, S worth selling, M maybe, J junk) and why.

    python3 tools/make_item_notes.py <Windower res/items.lua> <LandSandBoat sql folder> <AutoAttack aa_pops.lua>

NPC prices and recipes come from the LandSandBoat project's data (about right, not exact), pops
from AutoAttack's list. The named lists below are Claude's own calls. No auction house prices.
"""
import re
import sys

ABYSSEA = {15, 45, 132, 215, 216, 217, 218, 253, 254}
CRAFT = ['Woodworking', 'Smithing', 'Goldsmithing', 'Clothcraft', 'Leathercraft', 'Bonecraft', 'Alchemy', 'Cooking']
OWN = {
    'K': {
        'for Empyrean / Relic / Mythic / Ergon weapons, sells to players': [
            'Alexandrite', 'Pluton', 'Beitetsu', 'Riftborn Boulder', 'Heavy Metal', 'Riftdross', 'Riftcinder', 'H-P Bayld', 'Pluton Case', 'Beitetsu Box', 'Boulder Case'],
        'old Dynamis money, sells to players': [
            'O. Bronzepiece', 'M. Silverpiece', 'R. Goldpiece', '1 Byne Bill', '100 Byne Bill', '10,000 Byne Bill', 'T. Whiteshell', 'L. Jadeshell', 'R. Stripeshell'],
        'Imperial money': ['Imp. Brz. Piece', 'Imp. Slv. Piece', 'Imp. Mtl. Piece', 'Imp. Gold Piece'],
        'crystal clusters always sell': ['Fire Cluster', 'Ice Cluster', 'Wind Cluster', 'Earth Cluster', 'Lightning Cluster', 'Water Cluster', 'Light Cluster', 'Dark Cluster'],
        'opens for escha silt or beads': ['Silt Pouch', 'Bead Pouch'],
    },
    'M': {
        'keep a few, cures silence': ['Echo Drops'],
        'keep a few, cures most ailments': ['Remedy'],
        'keep a few, takes off curse and helps with doom': ['Holy Water'],
        'keep a few, removes stat downs and the like': ['Panacea'],
        'keep one if you have no Reraise III': ['Reraiser', 'Hi-Reraiser', 'Super Reraiser', 'Instant Reraise'],
    },
}


def main(res, sql, pops):
    items, sell, use = {}, {}, {}
    for m in re.finditer(r'\{id=(\d+),en="((?:[^"\\]|\\.)*)"[^\n]*?category="(\w+)"[^\n]*?flags=(\d+)[^\n]*?stack=(\d+)', open(res, encoding='utf-8').read()):
        items[int(m[1])] = (m[2].replace('\\"', '"'), m[3], int(m[4]) & 0xC000 != 0, int(m[5]))
    for line in open(sql + '/item_basic.sql', encoding='utf-8'):
        m = re.match(r'INSERT INTO `item_basic` VALUES \((\d+),.*,([^,]*),(\d+)\);', line)
        if m:
            sell[int(m[1])] = 0 if '@FLAG_NOSALE' in line or 'NO_SALE' in line else int(m[3])
    for line in open(sql + '/synth_recipes.sql', encoding='utf-8'):
        m = re.match(r"INSERT INTO `synth_recipes` VALUES \((.*?),'", line)
        v = [int(x) for x in m[1].split(',')] if m else None
        if v and not v[1]:   # not a desynthesis
            lv = v[3:11]
            top = max(range(8), key=lambda k: lv[k])
            for i in set(v[13:21]) - {0}:
                use.setdefault(i, []).append((lv[top], CRAFT[top]))
    popped = {}
    for line in open(pops, encoding='utf-8'):
        f = line.rstrip('\n').split('\t')
        if f[0] == 'N' and len(f) > 5:
            for i in f[5].split(','):
                if i.isdigit():
                    popped.setdefault(int(i), []).append((int(f[2]) not in ABYSSEA, f[1].replace('_', ' ')))
    own = {n: (k, why) for k, d in OWN.items() for why, l in d.items() for n in l}
    missing = set(own) - {x[0] for x in items.values()}
    if missing:
        print('no such item:', ', '.join(sorted(missing)))
    out, n = [], {}
    for i, (name, kind, rare, stack) in sorted(items.items()):
        if rare or i not in sell and i not in popped and name not in own:
            continue
        v, r = sell.get(i, 0), use.get(i, [])
        slot = v * stack
        gil = 'NPC pays about {:,}'.format(v) + (' each, {:,} a stack'.format(slot) if stack > 1 else '') if v else 'NPCs pay nothing'
        craft = max(set(c for _, c in r), key=[c for _, c in r].count) if r else None
        if name in own:
            k, why = own[name]
        elif i in popped:
            old, nm = sorted(popped[i])[0]
            k, why = 'M' if old else 'K', 'pops ' + nm
        elif v >= 1000 or slot >= 6000:
            k, why = 'S', gil
        elif len(r) >= 25:
            k, why = 'M', 'in %d recipes, mostly %s. %s' % (len(r), craft, gil)
        elif r and v >= 100 and max(l for l, _ in r) >= 90:
            k, why = 'M', 'for high-level %s. %s' % (craft, gil)
        elif slot >= 3000:
            k, why = 'M', gil
        else:
            k, why = 'J', gil
        n[k] = n.get(k, 0) + 1
        out.append('%d|%s|%s' % (i, k, why))
    with open('item_notes.txt', 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(out) + '\n')
    print(len(out), 'items', n)


if __name__ == '__main__':
    main(*sys.argv[1:4])
