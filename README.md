# Bridge

Bridge is a Windower 4 addon for FFXI that lets apps outside the game see what your characters are doing and send them commands. Those apps can be a Discord bot, a web page, or Claude on your PC.

It works through plain files, so anything that can read and write a file can use it. It runs on its own, so it keeps working even when another addon such as AutoAttack has crashed. It can reload that addon.

Current version: **1.46.1**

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
- `bridge farm <farm>`, `bridge update`, `bridge update all`, `bridge update check`, `bridge status`, `bridge portrait`
- `screenshot png` and `input /tell <name> <message>`

Anything else is refused and recorded in the out file. So is any line with a `;` in it, because Windower would run what follows as a second command.

### The status file

The status file holds:

- name and job;
- HP, MP and TP, with HP% and MP%;
- status: idle, engaged, dead, resting, event or mount;
- activity: walking, fighting, resting, standing, riding, talking or dead;
- zone, zone id and position;
- target: name, HP%, distance, and whether it is claimed;
- gil, and inventory used / max;
- Prism Powder and Silent Oil counts;
- buffs;
- `rates`: EP, CP and XP an hour, worked out as PointWatch does (the last 10 minutes);
- `dps`: party DPS, yours, and each member's, by Scoreboard's damage rules but over the last 10 minutes of fighting, so it differs from Scoreboard's number since its last reset;
- `aa`: what AutoAttack started (aa fight, pull, assist, or a farm), and `idle`: seconds since you were last in combat;
- `dragons`: Domain Invasion totals as an NPC gave them (`total`, `at`), and kills `since`;
- `gear`: item ids worn `now`, and last in `tp`, at a `ws` and `idle`;
- `ml`: master level; `mog_house`; `trust` for Trusts in the party;
- `totals`: kills, EP, CP, XP and deaths since Bridge loaded;
- `visitant_end`: when your time in Abyssea runs out (Unix time), while you have Visitant status;
- party: name, HP%, MP% and TP;
- `aa_farm`: AutoAttack's farm status. AutoAttack v9.14 and later write it to `autoattack/data/remote/<Character>_farm.txt`.

## Commands

| Command | What it does |
|---|---|
| `//bridge` | Shows where the files are. |
| `//bridge status` | Writes the status file now. |
| `//bridge update` | Gets the newest version from this repo and checks each file: its size, that `.lua` files load, and the version. Only then are the files replaced. The old files go to `backups/v<old>/`, and Bridge reloads itself. |
| `//bridge update check` | Only says whether a newer version is available. |
| `//bridge farm <farm>` | Sends `aa stop`, then starts that farm. AutoAttack is only reloaded when it doesn't answer or a newer version of it is on the PC. This is what **Restart farm** sends; pressing it again while it is on its way changes nothing. |
| `//bridge vorseals` | Reads your vorseals and Escha kills now, if you stand next to Affi, Dremi or Shiftrix, and says it all in the chat: monsters, NMs and dragons defeated, silt, tiers bought, what is ready to buy for how much, and what comes next. |
| `//bridge gear move <ids>` | Puts those pieces (item ids, separated by commas) into a wardrobe with room. This is what **Fix it** on the Gear page sends. |
| `//bridge update all` | Bridge, AutoAttack, GearSwap, FindAll and GardenHelper, and MuleLogger on a PC with Shadowhammer among the bot's `characters`: loads the ones that are not loaded, updates the ones GitHub has a newer version of (each with its own update command, so files are checked, the old ones kept, and nothing goes back a version), and adds missing `lua load` lines to `scripts/init.txt` (the file before that is `init.txt.bak-addons`; a line you commented out is left alone). Not during a farm, or while GardenHelper or MuleLogger is working; in a fight it waits for the end of it. |

## Discord bot

`bridge_bot.py` posts a card for each of your characters in a Discord channel: status, zone, time left in Abyssea, EP/hr, DPS, farm progress, HP / MP, target while fighting, bags (space, Prism Powder, Silent Oil, Red Curry Buns, Instant Reraise III, Instant Warp) and party. Under each card are buttons, a row for each category: fighting (Farm Tomb, Farm DI, Restart farm, AA fight, AA stop), the character (Home, Inventory, Gear, Stock Up, Vorseals, Friends), garden and mules (GH full, ML smart, ML login), and Bridge and the PC (Command…, Screenshot, New portrait, Mute 1 hour, Unstick, AA reload, Update Addons, Clean up and Shutdown). The answer is shown only to the person who pressed: the start of what the game says, up to 12 lines.

**Farm Tomb** starts AutoAttack's Master Level farm in King Ranperre's Tomb (`aa farm tomb`, AutoAttack 9.61 or newer). Press it on the party leader's card: the whole party stocks up, goes to the bats, gets the Level Sync and fights.

**Farm DI** starts AutoAttack's Domain Invasion farm (`aa farm beads`). If another farm is running, it asks first, then stops that one. In Command…, `farm di` and `farm beads` do the same. While that farm runs, the card also shows your dragon totals, once an NPC has told you them: ask for your totals while Bridge is loaded. They are kept in `data/dragons_<Character>.txt`, and kills after that talk show as +N.

**Home** warps the character home with AutoAttack's `aa warp`: the Warp spell if it can cast it, else the Warp Ring. If a farm is running, it asks first, then stops the farm. It doesn't warp in the middle of a fight.

**Accept raise** and **Go home** (red) are there only while the character is dead: on the card instead of its top row, and with the "has fallen" alert. Accept raise takes the raise that is offered, or the next one; Go home goes to the home point. They need AutoAttack v10.10.

**Disband** sends `aa disband`: a party of one that blocks invites is dropped at once, for example when a friend is away from the keyboard. With other players, Trusts or a farm it asks first. It doesn't disband in the middle of a fight.

**Stock Up** sends `aa buy stockup` (AutoAttack v9.29 or newer): the character travels to the shops and buys what is missing of 36 Prism Powder, 36 Silent Oil, 36 Red Curry Buns, 1 Instant Warp and 1 Instant Reraise III, and (AutoAttack v9.84) gets a new Emporox's Ring when it is gone or empty. If a farm is running, it asks first, then stops the farm. It only works for your `characters` and `farmers`.

**Shutdown** asks once, then the game does it by itself, with or without Discord: it finishes the fight at hand (3 minutes at most) and stops AutoAttack, warps out, goes to the Mog Garden, waits until everything has loaded, and closes the game with `/shutdown` (sent again every few seconds while the game refuses it). If the garden can't be reached, it closes in a town; out in the field it gives up and you get an alert. Pressing it again offers to cancel. In game: `//bridge shutdown` and `//bridge shutdown cancel`. It needs AutoAttack for the trips.

**Gear** shows what you have on, and what you last had on for TP, weapon skills and idle. The review compares your bags with the character's GearSwap files (`GearSwap/data/<Name>_<JOB>.lua`), for any job in the menu: **To move** (set pieces in a satchel, sack, case, safe or on a storage slip), **Missing** (named in a set, but you don't have them), **Not needed** (no set and no addon names them, and no other job you have leveled wears them), **Upgrades** (the same piece exists with a higher +) and **Wardrobe space**. Weapons are listed apart, because GearSwap files rarely name them. **Farm next** is a hand-written list per character and job (`farm_next.json`) of what to get next, where and why; it counts what you have of the gil, currencies (from FindAll's `//find cur`) and items it takes, and ticks off what you own by now. **Fix it** puts what is in reach into a wardrobe, **Clear inventory** does that with set pieces in your inventory. Nothing is ever dropped or sold from here. When a set piece ends up in the wrong bag, you get an alert with a Fix it button.

**Vorseals** shows your silt, Escha kills and dragon totals, which tiers can be bought and how far the next ones are. Bridge reads them without opening a menu when you stand still next to Affi, Dremi or Shiftrix and the Register of Deeds (once per visit; not while you have one of them targeted, and never while AutoAttack farms or fights). **Unstick** closes a menu the character hangs in (`aa nav unstick`). The menu under it shows what unlocks more of each: the missions, quests, titles and NMs still to do, from FindAll's quest log, the book and BG Wiki's list (`vorseals.py`).

**Friends** shows everyone whose PC runs Bridge and this bot on the server: job, place, what they are doing, farm progress, EP/hr, or since when they are offline. It reads the cards the PCs post, only in channels that whoever presses it can see too. Under the list, each friend who is online has **Home**, **Stock Up**, **Disband** and **Invite**. The first three go to the friend's PC, whose own list of allowed users decides; Invite makes your character here invite the friend (`aa invite <name>`). Under them, **Invite all**, **Everyone home**, **Everyone stock up** (Bridge 1.34 on the friends' PCs) and **Update everyone** (1.35); these three ask first. The list also shows whose addons are outdated or not loaded.

**Send logs now** sends the AutoAttack logs of that card's PC to #aa-learnings at once (what wasn't sent yet), and the release PC fetches them within seconds. The answer says when they are there, and the file's name.

**Clean up** shows what has piled up in the Windower folder (AutoAttack backups and GardenHelper packet logs older than 7 days, chat logs and screenshots older than 60) and moves it to the Recycle Bin, a button for each kind.

**Inventory** lists everything in the main inventory and the treasure pool: what GardenHelper does with it now, and what Claude advises, with the reason. Choose what to show, pick items, then **Save…**, **Sell**, **Drop**, **Drop when full** (only while farming with 5 or fewer free slots; otherwise its rule stays) or **Send…** (mailed as soon as there is 1; the other button takes any name and number). **Save…** also asks for the bag (`store_bag`) and whether to pull the item out of your other bags (`PullFromBags`); GardenHelper moves things at its `gh org` step, at the end of `gh full`, or at once with **Save and put away now**. **Claude's advice** does what is advised for each picked item. **Undo** takes the last change back, but not items that are gone. It asks again before dropping gear, Rare/Ex items or anything worth keeping. The rules go into GardenHelper's item table, which counts for all your characters; a copy of each day's first state is in `data/item_table_backups/`. The advice comes from `item_notes.txt`, which Claude worked out from NPC prices, recipes (both from the LandSandBoat project, so about right) and NM pop items; it doesn't know auction prices.

**Game memory** at the bottom of the card, next to the PC's name: how much of its 2 or 4 GB the game uses, and how much is left until it gets risky (the last 250 MB). The game is a 32-bit program, so this limit has nothing to do with how much memory the PC has. 🟢 500 MB or more left, 🟡 less, 🔴 restart the game soon. Under it, how much of that each addon uses, in MB (those under 1 MB together). Bridge asks Windower for that list twice an hour; it is read from Windower's `console.log`, which Bridge turns on when it is off. You get an alert when it turns 🟡 and when it turns 🔴.

**Update Addons** is for the PC of the card only. When it is done, the bot looks at what really runs in the game and says so for each addon; when the game doesn't answer any more, it says that instead. It first installs the addons that aren't on the PC at all (from their GitHub repositories, into Windower's `addons` folder; files that exist are never touched). An addon from before it could update itself is brought up to date the same way: its program files are replaced (the old ones go to its `backups` folder), your settings and everything in `data` stay. Then it sends `bridge update all` and shows what it did, addon by addon. If a farm is running or the character is fighting, it says so with the HP and asks first; **Yes** goes ahead (`bridge update all now`): a fight gets 20 seconds to end, the farm is stopped, and only a fight below 50% HP holds it back (2 minutes at most). Any other "not now" comes with an **Update anyway** button. When Bridge itself was updated, the bot restarts. What was running before goes on afterwards: a farm, `aa fight`, `aa pull` or `aa assist`.

The farm's progress is on the card itself. In Abyssea Attohwa it also says how many Miasmal Counteragents you carry. For AutoAttack's full text, use Command… with `aa farm status`. (The old **Farm status** button is still there for your own `buttons` list: `"show": "farm"`.)

You also get a direct message from the bot when:

| Kind | When |
|---|---|
| `start` | a farm, aa fight, pull or assist starts |
| `item` | the farm gets another of its item (at most every 10 min) |
| `stop` | a farm or AutoAttack stops, or goes quiet for 3 min |
| `idle` | AutoAttack is on but there was no fight for 5 min |
| `visitant` | less than 10 min left in Abyssea |
| `dead` | a character dies |
| `full` | the inventory is full |
| `tell` | someone sends the character a tell |
| `drop` | an item on your `alert` list drops |
| `gone`, `back` | a character is offline for 3 min, and when it returns |

### Set it up

1. At <https://discord.com/developers/applications>, choose **New Application** and name it. On its **Bot** page choose **Reset Token** and copy the token. It needs no privileged intents.
2. In your Discord server, create a text channel called `ffxi-bridge`.
3. Run `start_bot.bat` in `addons/Bridge/`. It needs Python 3 (<https://www.python.org/downloads/>) and installs `discord.py` itself. Paste the token (it stays hidden) and press Enter, press Enter again for the channel, and check the character names.
4. The window shows a link. Open it and add the bot to your server. The cards appear within 15 seconds. If the channel is private, give the bot access to it.

**A second PC of yours:** install Bridge there, copy `data/bot_config.json` from the first PC into its `addons/Bridge/data/` (it holds the token, so keep it off Discord and GitHub), and run `start_bot.bat`. Both PCs use the same bot and the same channel, with one card each. The PC's name is at the bottom of its card, and a card's buttons only reach its own PC. You can rename the channel at any time.

**A friend's PC with your bot:** he installs Bridge and Python, runs `start_bot.bat`, and enters your bot's token, his own channel, his character and his Discord user ID. The alerts from that PC then go to him, and he and you can press its buttons. Whoever has the token controls the bot, so give it only to people you trust, and never in a channel.

Keep the window open: the bot runs while it is open. To start it with Windows, put a shortcut to `start_bot.bat` in the folder that `shell:startup` opens.

**The token is the bot's password.** It is stored in `data/bot_config.json`, which is not in the release zip or on GitHub. Never post it. If it gets out, choose Reset Token again and run `start_bot.bat setup`.

### Pictures

- **Portrait:** press **New portrait** while the character stands idle, somewhere quiet, with the camera zoomed in and its name showing. Bridge turns it on the spot for four pictures and turns it back. The bot cuts out the head and shoulders and clears the background, on your PC (the first time it downloads about 40 MB for that: `numpy`, `onnxruntime` and the U²-Net p model). Pick the one with the face, move and zoom it inside the border, choose a **Background** (crystal light, night, sunset, forest, old map, white, dark, none or the game itself) light him with **Brighter** and **Darker** (a dark picture is brightened by itself), and choose a **Border** (gold, silver, blue, crimson or none), and press **Save**: it shows at the top right of the card. Every main job has its own portrait (`data/portraits/<Name>_<JOB>.png`) and the card shows the one of the job you are on. After a change to a job without one, stand still for 20 seconds. **By itself:** a character without a portrait for its job, mules too, gets one when it logs out: Bridge holds the `/logout` (MuleLogger's too) for about 10 seconds, 16 at most, while the bot takes it, then sends it. Standing still for a minute does it too. Four quick pictures, the one with the face (YuNet, on your PC), and the background and border you saved last. A button is only needed if you want a different one. `auto_portrait: false` turns that off. Your own picture works too: `data/portraits/<Name>_<JOB>.png` or `<Name>.png`.
- **Gear:** the equipment window as you wear it now, and as last seen in TP, at a weapon skill and idle. Augments come from findAll's gear log (`//find gear save`).
- **Screenshot:** the game as it is now. It works with other windows in front, but not while the game is minimized. Only this PC's own player can use it, because it shows your chat.

The bot photographs the game window itself. If Windows doesn't allow that, it asks Windower for a screenshot, and deletes that file afterwards.

### Tells and drops

- A tell comes to you as a direct message with a **Reply** button. AutoAttack's own messages are left out.
- In Command…, `alert <item>` tells you when that item drops into your treasure pool; `alert off <item>` stops it and `alert list` shows the list.

**Sortie plates** on the card: the normal plate is ready 20 hours after you enter Sortie. Ruspix's plate fills only with the time you could have entered and didn't (1 second for every 5), so from empty it is full 5 days after your last entry. Bridge reads the game's own numbers when you enter; until it has seen one entry on this PC the line says "about" (from FindAll). Entering from another PC isn't seen here.

The top lines say what the character is up to and for how long (**Chillin · 12 min**). Something else for less than a minute does not start the count again. The words change every 10 minutes and each time (Relaxing, Poking the neighbors, Watching the clouds ...); a farm always says what is farmed. `"fun_words": false` in `data/bot_config.json` keeps the plain ones.

**Odyssey** (under Sortie) says whether the character has a Moglophone and when the Pilgrim Moogle in Rabao gives the next one: 20 hours after the last one was picked up, not after it was used. A DM says when it is ready (kind `plate`, like the Sortie plate).

When a farm has ended, the last line of its section says so, with the time and the reason (**Farm stopped** 9:22 AM (5 minutes ago): Visitant status ran out, or **Farm completed** ...). The "has stopped" alert gives the reason too.

The bottom of the card shows the PC and how Bridge, AutoAttack, GearSwap, FindAll and GardenHelper (and MuleLogger on Shadowhammer's PCs) are doing there: **Not loaded**, **Outdated** (GitHub has a newer version than the one running) and **Updated**. Bridge asks the addons every 30 seconds, GitHub is looked up every 2 minutes. **Update Addons** loads and updates them all.

### Who can do what

- Everyone who can see the channel sees the cards.
- Only the bot's owner can press the buttons. To let a friend control this PC's characters, add their Discord user ID to `allowed_users`. When they press a button, the bot tells them their ID.

### More than one PC

Each PC runs its own bot for its own characters, and all can use the same channel. Friends should create their own bot, so nobody has to share a token. On your own second PC you can use the same token.

### Settings

In `data/bot_config.json` (restart the bot after a change):

| Setting | What it is |
|---|---|
| `channel` | Channel name or link. |
| `characters` | Your characters, the main one first: they send alerts and have the farm buttons. The PC has one card, which shows whoever is logged in there, such as a mule, and goes back to the main character when nobody is. A second game window gets a second card. While the card's character is offline, its commands go to the PC, and whoever is logged in there runs them. |
| `farmers` | Friends' characters that sometimes play on this PC: alerts and farm buttons like your own. |
| `allowed_users` | User IDs that may press the buttons, besides the bot's owner. |
| `owner_allowed` | `false`: the bot's owner can't press buttons and gets no alerts here. |
| `alerts`, `alert_users` | Alerts on or off, and who gets them (empty: the bot's owner). |
| `alerts_off` | Kinds of alert you don't want, for example `["item", "back"]`. The kinds: start, item, idle, gone, back, dead, full, stop, visitant, tell, drop, memory (the game's memory runs low), menu (in a menu for 90 seconds in the middle of a farm; the message has an Unstick button), stuck (a farm where nothing dies and no step gets done for 15 minutes; 45 for dragons), ep (EP/hr well under what the camp gave before), low (supplies), reraise (it was on and isn't any more), party (a player in the party is down, left or disconnected), gear (a set piece got into a bag it can't be put on from), vorseal (a new vorseal tier can be bought), plate (a new Sortie plate is ready, or Ruspix's plate is full). |
| `alerts_silent` | Kinds that come without a sound: `["start", "item", "back", "low", "plate"]`. **Mute 1 hour** turns all of this PC's alerts off for an hour; press it again to end that. |
| `low` | When supplies count as low: `{"prism_powder": 12, "silent_oil": 12, "red_curry": 4}`. `reraise3` and `instant_warp` work too. |
| `summary` | When to send the morning summary, by this PC's clock (`"08:00"`; `""` for none). It covers the last 12 hours: kills, EP, CP, dragons, farmed items and deaths, with a graph of EP/hr and DPS. |
| `clear_minutes` | The answers only you can see: a new one deletes the one before, and the last is deleted after this many minutes without use (10; 14 at most; 0 = the last one stays). |
| `auto_portrait` | `false`: portraits only when you press New portrait. |
| `nicknames`, `places` | Shorter names of friends and zones for the large lines at the top of the card, for example `"King Ranperre's Tomb": "the Tomb"`. |
| `show_gil` | `true` shows gil on the cards. |
| `card_seconds` | How often cards are refreshed (10 at least). |
| `buttons` | Your own buttons, in the format of `BUTTONS` in `bridge_bot.py`. A button can have `"not_on": ["Name"]` or `"only_on": ["Name"]` to leave it off some characters' cards. |

What was pressed, and by whom, is in `data/bot.log`.

## AutoAttack learning from every PC (v1.16.0)

Each PC's AutoAttack learns mob spots, IDs and respawn times, NM timers, navigation tricks (stuck spots, escapes, doors and objects that move you), camps and routes. To get that back to the PC that builds AutoAttack releases:

1. Create a private channel **#aa-learnings** on the server that only the bot can see.
2. On a friend's PC, the bot zips what AutoAttack learned (`autoattack/data/sync/` and the NM log) and posts it there **once an hour**, only when something changed.
3. On the release PC (`learn_keeper`, default `MarksPC`), the bot checks the channel every 15 minutes and unpacks each new post into `autoattack/data/sync/`. No OneDrive is used. Only the known learning file names are taken, none bigger than 2 MB, and nothing in them is run.
4. The next AutoAttack release merges the folder into the shipped data, and everyone gets it with `aa update`.

**Domain Invasion news** goes to the same channel: when a PC hears about a dragon (Unity chat, or the kill itself), the bot posts it there: could appear soon, its monsters are up, is up, killed, each with the time and the spot on the map. Every PC's card shows the newest one of its own world. `"share_di": false` turns it off.

**AutoAttack's log files** (v1.39.0, needs AutoAttack v9.98) go the same way, so that problems on any PC can be looked up in one place. Every 15 minutes a friend's bot sends only what is new in `autoattack/data/logs/`, zipped (about 25 KB an hour while farming); when little is new, once an hour; nothing new, nothing. The release PC puts the parts together in `autoattack/data/sync/logs/<character>/aa_<character>_<date>_<PC>.log`, adds its own logs once an hour, and keeps a month of them. The logs hold what AutoAttack did and the commands it was given, not tells or chat. `"share_logs": false` in a PC's `data/bot_config.json` turns it off there.

**Settings to review** (v1.43.0): copies of a friend's `autoattack/aa_config.lua` and `GardenHelper/ItemTable*.lua` go the same way when they change, at most once an hour, into `autoattack/data/sync/configs/<PC>/` on the release PC, with the version before as `.before`. They are only for looking at: nothing loads them there, no release contains them, and nobody's own file is ever changed. `"share_configs": false` turns it off on a PC.

Settings in `data/bot_config.json`: `learn_channel` (default `aa-learnings`) and `learn_keeper` (the release PC) and `learn_sync_dir` (its folder; default `autoattack/data/sync`).

## Releasing

1. Change `_addon.version` in `Bridge.lua`.
2. Run `python3 tools/make_release.py` (writes `manifest.txt` and the zip in `releases/`).
3. Commit and push to `main`.
