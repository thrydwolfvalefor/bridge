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
import json
import logging
import os
import platform
import re
import socket
import sys
import time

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

# {farm} = the last farm AA reported (or the last "aa farm ..." sent from Discord).
# "confirm": asks first. "edit": opens the command box with the text filled in.
# Your own list: "buttons" in bot_config.json (it replaces this one; 24 at most).
BUTTONS = [
    {'label': 'Restart farm', 'style': 'green', 'commands': ['lua r autoattack', 'wait 8', 'aa farm {farm}']},
    {'label': 'Farm status', 'style': 'blue', 'commands': ['aa farm status']},
    {'label': 'Reload AA', 'style': 'grey', 'commands': ['lua r autoattack']},
    {'label': 'Top off pots', 'style': 'grey', 'commands': ['aa buy pots 72']},
    {'label': 'Stop AA', 'style': 'red', 'commands': ['aa stop']},
    {'label': 'GH full', 'style': 'grey', 'commands': ['gh full']},
    {'label': 'ML smart', 'style': 'grey', 'commands': ['ml smart'], 'confirm': True},
    {'label': 'ML login', 'style': 'grey', 'edit': 'ml login '},
]
DEFAULTS = {
    'token': '', 'channel': 'ffxi-bridge', 'characters': [],
    'allowed_users': [],    # Discord user IDs that may press buttons, besides the bot's owner
    'owner_allowed': True,  # the bot's owner may press buttons / gets the alerts
    'alerts': True, 'alert_users': [],  # IDs that get alerts by DM (empty: the bot's owner)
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
    farm = None
    h = re.search(r'farm loop (.+?) -- ', text[0]) if text else None
    if h:
        farm = h.group(1)
        w = re.search(r': have \d+ of (\d+)\.$', text[0])
        if w:
            farm += ' ' + w.group(1)
    return {'running': not m.group(2), 'age': now - t, 'farm': farm, 'lines': text}


def farm_command(cmd):
    """'aa farm X' typed in Discord -> X, when X is a farm and not status / stop."""
    m = re.match(r'aa farm (.+)$', cmd.strip(), re.I)
    if m and m.group(1).split()[0].lower() not in ('status', 'st', 'stop', 'spot'):
        return m.group(1).strip()


class Watcher:
    """Turns the statuses into alerts. Each alert comes once, until the state clears."""

    def __init__(self):
        self.seen, self.first, self.flags, self.quiet = {}, {}, {}, {}

    def step(self, statuses, watched, now):
        for n, s in statuses.items():
            if age(s, now) <= FRESH:
                if n not in self.seen or now - self.seen[n] > OFFLINE_ALERT:
                    self.first[n] = now
                self.seen[n] = now
        res = []
        for n in watched:
            s = statuses.get(n)
            if not s or n not in self.seen:   # not online since the bot started
                continue
            on = age(s, now) <= FRESH
            f = farm_info(s, now)
            fl = self.flags.setdefault(n, {})

            def flag(key, cond, text):
                if cond and not fl.get(key) and now >= self.quiet.get(n, 0):
                    res.append(text)
                fl[key] = bool(cond)
            gone = now - self.seen[n] > OFFLINE_ALERT
            # another character logged in since: a character change, not a crash
            swapped = any(o != n and now - t <= FRESH and self.first.get(o, 0) > self.seen[n] for o, t in self.seen.items())
            flag('gone', gone and not swapped, '**%s** went offline %d min ago (game closed, crashed or logged out). Last seen in %s.' % (
                n, (now - self.seen[n]) // 60, s.get('zone')))
            if not on:
                continue
            flag('dead', s.get('status') == 'dead', '**%s** is dead in %s.' % (n, s.get('zone')))
            m = re.match(r'(\d+)/(\d+)$', str(s.get('inventory')))
            flag('full', m and int(m.group(2)) > 0 and int(m.group(1)) >= int(m.group(2)), "**%s**'s inventory is full (%s)." % (n, s.get('inventory')))
            if f:
                if f['running'] and f['age'] < 90:
                    fl['farming'], fl['farmend'] = True, False
                elif fl.get('farming') and (not f['running'] or f['age'] > FARM_STALE):
                    fl['farming'] = False
                    flag('farmend', True, '**%s**: %s. %s' % (n, 'the farm stopped' if not f['running'] else 'AutoAttack stopped reporting its farm',
                                                             f['lines'][0] if f['lines'] else ''))
        return res


# --- setup -------------------------------------------------------------------
def setup(cfg):
    print('\nBridge bot setup (kept in data\\bot_config.json on this PC only)\n')
    known = sorted(Game(DATA).statuses())
    t = input('Bot token (Discord Developer Portal > your app > Bot > Reset Token): ').strip()
    if t:
        cfg['token'] = t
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

    def bar(p):
        p = max(0, min(100, int(p or 0)))
        n = (p + 5) // 10
        return '`%s%s` %d%%' % ('█' * n, '░' * (10 - n), p)

    def cut(s, n):
        return s if len(s) <= n else s[:n - 1] + '…'

    def card(name, s, now):
        s = s or {}
        on = bool(s) and age(s, now) <= FRESH
        dead = s.get('status') == 'dead'
        col = 0x747F8D if not on else 0xD83C3E if dead else 0x3BA55D
        e = discord.Embed(title='%s  %s' % (name, s.get('job') or ''), colour=col)
        e.set_footer(text=PC)
        if not s:
            e.description = 'Not seen yet.'
            return e
        e.description = ('**%s** in %s' % (s.get('status'), s.get('zone')) if on else '**offline**, last in %s' % s.get('zone')) + \
            '\nUpdated <t:%d:R>' % int(s.get('updated') or 0)
        f = farm_info(s, now)
        if f and f['lines']:
            head = 'Farm' if on and f['running'] and f['age'] < 90 else 'Last farm (not running)'
            e.add_field(name=head, value=cut('\n'.join(f['lines']), 1000), inline=False)
        if not on:
            return e
        e.add_field(name='HP / MP', value='%s\n%s\nTP %s' % (bar(s.get('hpp')), bar(s.get('mpp')), s.get('tp')))
        t = s.get('target')
        if t:
            e.add_field(name='Target', value='%s\n%s%% at %s y' % (t.get('name'), t.get('hpp'), t.get('distance')))
        bag = 'Inventory %s\nPrism Powder %s\nSilent Oil %s' % (s.get('inventory'), s.get('prism_powder'), s.get('silent_oil'))
        if cfg['show_gil']:
            bag += '\nGil {:,}'.format(int(s.get('gil') or 0))
        e.add_field(name='Bags', value=bag)
        if s.get('party'):
            e.add_field(name='Party', value=cut('\n'.join('%s %s%%' % (p.get('name'), p.get('hpp')) for p in s['party']), 1000))
        if s.get('buffs'):
            e.add_field(name='Buffs', value=cut(', '.join(map(str, s['buffs'])), 1000), inline=False)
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
            await self.bot.run_commands(it, self.name, [re.sub(r'^/+', '', self.box.value.strip())])

    class Bot(discord.Client):
        def __init__(self):
            super().__init__(intents=discord.Intents(guilds=True), allowed_mentions=none)
            self.state = {'cards': {}, 'farms': {}}
            try:
                self.state.update(load_json(STATE, {}))
            except ValueError:
                pass
            self.watch, self.owners, self.shown = Watcher(), set(), {}
            self.chan, self.said, self.next_cards = None, None, 0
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
                f = farm_info(s, now)
                if f and f['farm'] and f['running'] and f['age'] < 90 and self.state['farms'].get(n) != f['farm']:
                    self.state['farms'][n] = f['farm']
                    save_json(STATE, self.state)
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
                    if b.get('edit'):
                        await it.response.send_modal(CommandBox(self, name, b['edit']))
                    elif b.get('confirm') and not yes:
                        v = discord.ui.View(timeout=None)
                        v.add_item(discord.ui.Button(label='Yes, ' + b['label'], style=discord.ButtonStyle.danger, custom_id=cid(name, 'y%d' % i)))
                        await it.response.send_message('%s on %s? This can log the character out.' % (b['label'], name), view=v, ephemeral=True)
                    else:
                        await self.run_commands(it, name, b['commands'])
            except discord.HTTPException as e:
                log.warning('button: %s', e)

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
                text = '\n'.join(lines).replace('`', "'")
                if text != shown:
                    shown, last = text, time.time()
                    text = text if len(text) < 1800 else '…' + text[-1800:]
                    await it.edit_original_response(content='**%s**\n```\n%s\n```' % (name, text))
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
