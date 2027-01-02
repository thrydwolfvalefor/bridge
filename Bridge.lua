--[[
Bridge -- a way in and out of the game for apps outside it (a Discord bot, a web page,
Claude on your PC). Mark, 12-29: "let's build bridge".

  IN : data/inbox/<character>.txt (or data/inbox/all.txt): one command a line, run once
       (the file is emptied as it is read). Only commands on the allow list run:
         aa ...  gh ...  ml ...  gs ...              addon commands
         lua r|reload|l|load|u|unload <addon>        (re)load an addon -- AA after a crash too
         wait <seconds>                               a pause
       Your own list: data/allow.txt, one Lua pattern a line (replaces the one above).
  OUT: data/out/<character>.txt -- what ran, what was refused, and the addons' chat lines
       ([AA], GardenHelper, MuleLogger ...) for 20 s after each command.
       data/status/<character>.json -- every 5 s: job, HP/MP/TP, zone, position, status,
       target, buffs, gil, inventory space, Prism Powder / Silent Oil, party, and the
       farm status AA writes (autoattack/data/remote/<character>_farm.txt).

  //bridge                 where the files are
  //bridge status          the status file written now
  //bridge update          the newest version from GitHub (github.com/thrydwolfvalefor/bridge),
                           checked file by file, then Bridge reloads itself
  //bridge update check    only says whether a newer version is there
  //bridge update all      Bridge, AutoAttack, GearSwap, FindAll, GardenHelper (and MuleLogger on
                           Shadowhammer's PCs): loads what is not loaded, gets what is newer on GitHub, adds what is missing to scripts/init.txt
  //bridge farm <farm>      aa stop, then that farm (reloads AutoAttack only when it doesn't answer)
  //bridge gear move <ids>  puts those pieces (item ids, with commas) into a wardrobe with room
  //bridge shutdown         finishes the fight, warps out, goes to the Mog Garden (AutoAttack does
                           both trips), then /shutdown; //bridge shutdown cancel stops that

v1.1.0 (Mark, 12-29: "ensure that bridge has an //bridge update, command to get the latest
update from github")
v1.2.0 (Mark, 12-29: the Discord bot): bridge_bot.py + start_bot.bat ship with Bridge; a line
with a ; in it is refused (Windower runs what follows it as a second command, which the allow
list never saw).
v1.3.0 (Mark, 12-29: "streamlined and snazzy", "alerts are great. Include maybe new farms that
are started, and aa fight", "include EP/HR from PointWatch, include DPS from scoreboard"): the
status file has rates (EP / CP / XP an hour, PointWatch's formula), dps (Scoreboard's damage
rules, last 10 min of fighting), aa (what AA started) and idle (s since the last fight). Other
addons can't be read from here, so Bridge measures these itself. The bot: short farm view,
answers keep their start, moogle-style alerts, the token hidden in setup.
v1.3.1 (Mark, 12-29: "abyssea time remaining, add that also"): visitant_end in the status file.
v1.4.0 (Mark, 12-30: "Walking / Fighting / Resting / etc.", a Farm DI button): activity in the
status file (walking is worked out from your position), and for aa farm beads the beads, the
dragons, beads an hour and AA's last word on it.
v1.5.0 (Mark, 12-30: morning summary): totals (kills, EP, CP, XP, deaths since Bridge loaded),
and away = true for party members in another zone.
v1.5.1 (Mark, 12-30: "I only want the data if it's accurate ... when you talk to certain NPCs and
you ask it about totals you can get dragon totals"): the Domain Invasion dragon totals, taken
from what an NPC tells you, kept in data/dragons_<character>.txt.
v1.6.0 (Mark, 12-30: "Let's try them out. But the character icon should be automated from in the
game somehow"): bridge portrait (turns you on the spot and takes four clean screenshots, only when
standing idle), screenshot png, what you wear now / in TP / at a weapon skill / idle, tells
(data/tells_<character>.txt) with input /tell for the answer, and drops (data/drops_<character>.txt).
v1.6.1 (Mark, 12-30: a reload Bridge button): the bot only -- Update Bridge.
v1.6.2 (Mark, 12-30: "no screenshot came", "add a small bridge version next to the device"):
version in the status file. Windower's screenshot command can report a file it never wrote (known
with D3D wrappers), so bridge portrait now only turns you and says when ("portrait: shot N"); the
bot photographs the window. bridge portrait files = Windower's screenshots, the way before.
v1.6.3 (Mark, 12-30: "didn't include the head"): the bot only -- the portrait is aimed from the
name tag, and you can move and zoom it.
v1.7.0 (Mark, 12-30: large name, job and activity lines at the top of the card): master level,
mog_house, and trust = true for Trusts in the status file.
v1.7.1 (Mark, 12-30: "trim out the background ... head and shoulders"): the bot only.
v1.7.2 (Mark, 12-30: no gaps between the top lines): the bot only.
v1.7.3 (Mark, 12-30: a more magical symbol for MP): the bot only.
v1.7.4 (Mark, 12-30: name, job and activity together, then a space; another MP symbol): the bot only.
v1.7.5 (Mark, 12-30: the newest version on GitHub next to yours): the bot only.
v1.7.6 (Mark, 12-30: the portrait made every line too narrow on the phone): the bot only.
v1.7.7 (Mark, 12-30: name, jobs, location, activity): the bot only.
v1.8.0 (Mark, 12-30: backgrounds and a border for the portrait): the bot only.
v1.8.1 (Mark, 12-30: the pictures were too dark): the bot only.
v1.8.2 (Mark, 12-30: commands go to the PC, whoever is logged in): the bot only.
v1.8.3 (Mark, 12-30: GH full, ML smart and ML login run at once): the bot only.
v1.9.0 (Mark, 12-30: a portrait by itself for every mule, right after its login): bridge portrait
fast = shorter stops, half way round first (the camera starts behind you).
v1.9.1 (Mark, 12-30: "bridge needs to pause ML so that it can get its screenshots"): the first
/logout of a character without a portrait (MuleLogger's or yours) waits until the pictures are
taken, 16 s at most, then Bridge sends it. Only while the bot runs.
v1.9.2 (Mark, 12-30: the party beside the bags on the phone too; friends on this PC, a second PC):
the bot only.
v1.9.3 (Mark, 12-30: you in the party list, a Home button instead of Farm status, BAGS and PARTY over
their columns): the bot only.
v1.9.4 (Mark, 12-30: red curry, Reraise III and Instant Warp on the card): counted in the status file.
v1.10.0 (Mark, 12-30: a Drop Junk button): bag = what is in the main inventory (not worn, not in a
bazaar) and pool = the treasure pool, as "id:count,..." in the status file.
v1.11.0 (Mark, 12-30: Yes for Reraise III and Warp, a Stock Up button, advice next to each item in
Drop Junk): the bot, and item_notes.txt.
v1.11.1 (Mark, 12-30: "LOTS of loot I don't need right now"): Drop Junk picks by kind; the bot only.
v1.11.2 (Mark, 12-30: old answers pile up under the card in Discord on Windows): the bot only.
v1.11.3 (Mark, 12-30: no ML buttons for Myth, Vayne and Scrache): the bot only.
v1.12.0 (Mark, 12-30: Inventory instead of Drop Junk, an Update AA button): aa update's answers are
listened to for 90 s.
v1.12.1 (Mark, 12-30: which bag for Save, and PullFromBags): the bot only.
v1.12.2 (Mark, 12-30: Bridge on a friend's PC): the bot's setup asks who plays there.
v1.13.0 (Mark, 12-30: "a button 'Shutdown' that finishes current fight, warps out, takes you to your
mog garden, then does a shutdown"): //bridge shutdown, //bridge shutdown cancel.
v1.13.1 (Mark, 12-30: AutoAttack's version at the bottom of the card): the bot only.
v1.13.2 (Mark, 12-30: the GitHub version was older than the installed one): the bot only.
v1.13.3 (Mark, 12-30: "it tried to send a shutdown command before the garden fully loaded"): waits until
he can act; when the game refuses /shutdown it is sent again after 5 s (was 60 s).
v1.13.4 (Mark, 12-30: a portrait for each job): a missing one 20 s after a job change; the bot only.
v1.14.0 (Mark, 12-30: "Not Loaded / Updated / Outdated", "Update Addons, and this button would also load
them", init.txt): //bridge update all; which addons are loaded goes into the status file.
v1.14.1 (Mark, 12-30: "updated 4 seconds ago" under the name): the bot only.
v1.15.0 (Mark, 12-30: GearSwap for every character, MuleLogger on Shadowhammer's PCs): both are watched,
loaded and updated like the others.
v1.15.1 (Mark, 12-30): GearSwap after AutoAttack, before FindAll.
v1.15.2 (Mark, 12-30: an AA fight button; AA stop and AA reload named like the commands): the bot only.
v1.16.0 (Mark, 12-30: "get all the learnings from Joe and Bugsy's PCs for auto attack back to my PC"):
the bot only. A PC without the sync folder posts what its AutoAttack learned (autoattack/data/sync and
the NM log, AA v9.33+) to #aa-learnings once an hour when it changed; the PC with the sync folder takes
the new posts into it, and the next AutoAttack release ships them. Bot settings: learn_channel,
learn_sync_dir.
v1.16.1 (Mark, 12-30: Inventory looked cut off after Prism Powder): 25 items a page, a clear Next button; the bot only.
v1.16.2 (Mark, 12-30): BAGS on the card is now ITEMS; the bot only.
v1.17.0 (Mark, 12-30: more alerts): stuck farm, EP drop, supplies low, no Reraise, party member down
or gone, Sortie plate; silent and loud ones; Mute 1 hour; the bot only.
v1.17.1 (Mark, 12-30 20:11: "When I give a confirmation to update add-ons, it should [not] reject me"):
//bridge update all now = the Yes: stops the farm itself and goes ahead. It only holds back while he is
fighting below 50% HP. A farm that was just stopped no longer counts as running (AA's farm file says
"running" for up to 90 s after: 20:08:42 stopped, 20:08:54 refused).
v1.18.0 (Mark, 12-30 20:16: "get a timer on the ruspix plate"): Ruspix's plate next to the Sortie plate, on
the card and as an alert. Bridge reads the game's own lines at Sortie and at Ruspix (data/plates/).
v1.18.1 (Mark, 12-30): the Sortie plate and Ruspix's plate in one row on the card; the bot only.
v1.18.2 (Mark, 12-30): the farm bar stays at 100% from the last pop until the NM is dead and its drops
are counted; the bot only.
v1.18.3 (Mark, 12-30: "which vorseals are unlocked, and which are ready to be purchased"): first step, what
Affi, Dremi and Shiftrix send is written to data/vorseals_<character>_raw.txt; nothing is sent or chosen.
v1.19.0 (Mark, 12-30: "a status of all your friends and where they're at and what they're doing"): a Friends
button; the bot only.
v1.20.0 (Mark, 12-30 20:57: Restart farm did nothing after an update, pressed over and over): //bridge farm
<farm>. Each press reloaded AutoAttack and so stopped the farm of the press before, 8 s were not always
enough for it to load, and what was under way got lost when the update reloaded Bridge.
v1.20.1 (Mark, 12-30 21:10: "AA stop and then farm restart is all that's needed"): //bridge farm reloads
AutoAttack only when it doesn't answer or its file is newer than what runs.
v1.21.0 (Mark, 12-30 21:31): the gear review: the bags in data/bags_<name>.json, //bridge gear move <ids>.
After an update what ran before goes on: a farm of any kind, aa fight / pull / assist (when AA didn't
carry on by itself).
  v1.22.0  Bot: Farm next on the Gear page (farm_next.json); weapons apart from the gear no set uses.
  v1.22.1  the vorseal recorder hears every NPC and book in the Escha zones; menu pictures (data/vorseal_pics.txt).
  v1.23.0  vorseals: kills, silt and tiers read next to the Escha NPCs without a menu; //bridge vorseals.
  v1.23.1  //bridge vorseals: kills, NMs, dragons, silt, tiers bought, ready to buy with the price, what is next.
  v1.23.2  Bot: the card says which vorseal comes next, and the monsters, NMs and dragons defeated.
  v1.24.0  vorseals: what is unlocked is read too; silt and beads also from the currency menu.
  v1.25.0  vorseals: the NMs in the book of each zone; the bot shows what unlocks more (vorseals.py).
  v1.26.0  the vorseal reading can't get you stuck in a menu any more: see VR.ask.
  v1.26.1  no vorseal reading while AutoAttack farms or fights: it talks to the same NPCs.
  v1.27.0  Bot: Update Addons installs the addons that aren't on the PC.
  v1.27.1  Bot: Update Addons also replaces addons too old to update themselves.
  v1.28.0  Domain Points (held, today) and the charges on Emporox's Ring in the status.
  v1.28.1  Bot: Emp Ring says No for a character without it.
  v1.28.2  Escha Beads count up with every dragon. Bot: ITEMS lines up; the Domain Invasion farm in plain words.
  v1.28.3  Bot: Domain Points: 980 (today: 0/100).
  v1.29.0  Hears where the Domain Invasion dragon is and when it was killed (Unity chat, or the kill
           itself); the bot posts it in #aa-learnings and every PC's card shows the newest.
  v1.30.0  Bot: Farm Tomb (aa farm tomb) is the first button; Home, Vorseals and Friends are with the
           other blue ones. The card knows the Tomb farm, and it starts again after an update.
  v1.31.0  Bot: Home, Stock Up and Invite for each friend on the Friends page; no Party & buffs button.
  v1.32.0  Domain Invasion: every Unity chat notice is its own post in #aa-learnings, with the spot on the map.
  v1.33.0  Less work every 5 s (all bags are gone through twice a minute, not each time); the Escha packet
           recorder is gone, its job is done. Bot: tidies old copies and logs when it starts, says when Escha
           Beads are full.
  v1.34.0  The status says how far the next Master Level is, and for the Tomb farm the camp, who is waited
           for and what this run gave. Bot: party buttons on the Friends page, a countdown to the next
           Domain Invasion dragon, a hung menu alert, Clean up.
  v1.35.0  Bot: Update Addons looks in the game what runs afterwards and says which PC it was; Update everyone
           on the Friends page, which shows whose addons are outdated.
  v1.40.0  The Miasmal Counteragents you carry, for the farm lines of the card while you farm in Abyssea Attohwa.
           Bot: Send logs now -- that PC's AutoAttack logs at once to #aa-learnings, and MarksPC fetches them.
  v1.43.0  Bot: while the character is dead, two red buttons instead of the card's top row, and with the alert:
           Accept raise and Go home (AutoAttack v10.10: aa ko raise / aa ko home). Everyone's aa_config.lua and
           ItemTable files as review copies on the release PC.
  v1.46.1  Bot: a megaphone for the Odyssey line.
  v1.46.0  The Moglophone (Odyssey): when one was picked up (the next one 20 h after that, not after going in) and
           whether you have one. Bot: an Odyssey line on the card, and an alert.
  v1.45.1  Bot: Disband is red, next to Shutdown; Send logs now took its place.
  v1.45.0  When and why the last farm ended (from what AutoAttack says), kept over reloads: farm_end in the status;
           Bot: the last line of the card's farm section, and in the "has stopped" alert.
  v1.44.0  Bot: the card's top lines say for how many minutes the character has been up to that, in many different words.
  v1.41.0  Bot: AutoAttack's trails (the ground walked, in 3D) go to #aa-learnings too and MarksPC takes them in;
           only the learning files that changed are sent (all of them once a day).
  v1.42.0  Bot: the NM watch logs go to #aa-learnings as what they gained only (whole once a day).
  v1.39.1  Bot: no OneDrive any more: learnings and logs from the other PCs are kept in autoattack/data/sync on
           the release PC (MarksPC); logs for a month.
  v1.39.0  Bot: AutoAttack's log files from every PC go through #aa-learnings to the release PC, kept there.
  v1.38.1  Bot: Home is green and stands right before GH full; Disband is in its old row.
  v1.38.0  Bot: a Disband button on the card and for each friend on the Friends page (aa disband).
  v1.37.0  Bot: an alert when the game's memory runs low. Each addon's memory also on a PC whose Windower doesn't
           write its console.log: Bridge turns that on (console_log 1) before it asks.
  v1.36.0  Bot: the game's memory and each addon's at the bottom of the card (Bridge asks Windower for the
           list, lua memory, twice an hour; it goes to the console). Less work for each chat line, and memory is
           collected sooner.
]]
_addon.name = 'Bridge'
_addon.author = 'Shadowhammer'
_addon.version = '1.46.1'
_addon.commands = {'bridge'}

local res = require('resources')

local B = {t_in = 0, t_st = 0, echo = 0}
local U = {}   -- v1.14.0: the other addons
local R = {}   -- v1.20.0: the farm to start
local M = {at = {}}   -- v1.21.0: the gear in the bags; at: when a set was last seen worn
local Z = {gen = 0}   -- v1.13.0: the shutdown: step = what it is doing, failed = why it gave up
-- v1.13.3: the game's answer to a /shutdown just sent (15:05:08 on 12-30, 13 s after the garden:
-- "You cannot use that command at this time.")
function Z.heard(s)
    if not Z.sent or os.clock() - Z.sent > 5 then return end
    if s:find('You cannot use that command', 1, true) then Z.no = 'busy'
    elseif s:find('close the currently open window', 1, true) then Z.no = 'window' end
end
collectgarbage('setpause', 120)   -- v1.36.0, as AutoAttack has it
collectgarbage('setstepmul', 300)
local DIR = windower.addon_path .. 'data/'

local function mkdirs()
    for _, d in ipairs({'', 'inbox/', 'out/', 'status/'}) do
        local p = DIR .. d
        if windower.create_dir and not (windower.dir_exists and windower.dir_exists(p)) then pcall(windower.create_dir, p) end
    end
end

local function me_name()
    local p = windower.ffxi.get_player()
    return p and p.name or nil
end

local function out(s)
    local n = me_name()
    if not n then return end
    local f = io.open(DIR .. 'out/' .. n .. '.txt', 'a')
    if f then f:write(os.date('%Y-%m-%d %H:%M:%S ') .. s .. '\n'); f:close() end
end

-- the allow list
local ALLOW_DEFAULT = {
    '^aa$', '^aa%s', '^gh%s', '^gh$', '^ml%s', '^ml$', '^gs%s',
    '^lua [rlu] [%w_%-]+$', '^lua reload [%w_%-]+$', '^lua load [%w_%-]+$', '^lua unload [%w_%-]+$',
    '^wait%s+%d+%.?%d*$', '^bridge update$', '^bridge update check$', '^bridge update all$', '^bridge farm .+$', '^bridge gear move [%d,]+$', '^bridge vorseals$', '^bridge update all now$', '^bridge status$',
    '^bridge portrait$', '^bridge portrait files$', '^bridge portrait fast$', '^bridge shutdown$', '^bridge shutdown cancel$', '^screenshot png$', '^input /tell %a+ .+$',   -- v1.6.0
}
local function allow_list()
    local f = io.open(DIR .. 'allow.txt', 'r')
    if not f then return ALLOW_DEFAULT end
    local l = {}
    for line in f:lines() do
        line = line:gsub('^%s+', ''):gsub('%s+$', '')
        if line ~= '' and not line:match('^#') then l[#l + 1] = line end
    end
    f:close()
    return #l > 0 and l or ALLOW_DEFAULT
end
local function allowed(cmd)
    if cmd:find('[;%c]') then return false end   -- v1.2.0: one command a line
    local c = cmd:lower()
    for _, p in ipairs(allow_list()) do if c:match(p) then return true end end
    return false
end

-- the inbox
local function read_inbox()
    local n = me_name()
    if not n then return end
    for _, nm in ipairs({n .. '.txt', 'all.txt'}) do
        local p = DIR .. 'inbox/' .. nm
        local f = io.open(p, 'r')
        if f then
            local s = f:read('*a') or ''
            f:close()
            if s:find('%S') then
                local w = io.open(p, 'w'); if w then w:close() end
                local lines = {}
                for l in s:gmatch('[^\r\n]+') do
                    l = l:gsub('^%s+', ''):gsub('%s+$', '')
                    if l ~= '' and not l:match('^#') then lines[#lines + 1] = l end
                end
                return lines, p
            end
        end
    end
end

local function run(lines, path)
    B.busy = true
    coroutine.schedule(function()
        for i, l in ipairs(lines) do
            if not allowed(l) then
                out('REFUSED: ' .. l)
            elseif l:lower():match('^wait') then
                coroutine.sleep(math.min(tonumber(l:match('(%d+%.?%d*)')) or 1, 600))
            else
                local c = l:lower()
                local self_reload = c:match('^lua [ru] bridge$') or c:match('^lua reload bridge$') or c:match('^lua unload bridge$')
                if self_reload then   -- the rest goes back for the new Bridge
                    local rest = {}
                    for k = i + 1, #lines do rest[#rest + 1] = lines[k] end
                    if #rest > 0 then local f = io.open(path, 'w'); if f then f:write(table.concat(rest, '\n') .. '\n'); f:close() end end
                end
                out('ran: ' .. l)
                if c:match('^aa stop') or c:match('^aa farm') then R.clear() end   -- decided otherwise
                B.echo = os.clock() + (c:match('^aa update') and 90 or 20)
                windower.send_command(l)
                if self_reload then return end
                coroutine.sleep(1)
            end
        end
        B.busy = nil
    end, 0)
end

-- ---------------------------------------------------------------------------
-- v1.3.0: EP / CP / XP an hour as PointWatch works it out: what came in over the last 10
-- minutes / the age of the oldest of it (0 until that is 29 s)
-- ---------------------------------------------------------------------------
local PTS = {ep = {}, cp = {}, xp = {}}
local TOT = {sid = os.time(), kills = 0, ep = 0, cp = 0, xp = 0, deaths = 0}   -- v1.5.0
local DEFEAT = {[6] = true, [20] = true, [97] = true, [113] = true, [406] = true, [605] = true, [646] = true}
local HIT = {}   -- [mob id] = when we last damaged it
local PT_MSG = {[809] = 'ep', [810] = 'ep', [718] = 'cp', [735] = 'cp', [8] = 'xp', [105] = 'xp'}
local function u16(d, o) local a, b = d:byte(o + 1, o + 2); return a + b * 256 end
local function u32(d, o) return u16(d, o) + u16(d, o + 2) * 65536 end
windower.register_event('incoming chunk', function(id, data)
    if (id ~= 0x02D and id ~= 0x029) or #data < 0x1A then return end
    local msg = u16(data, 0x18) % 32768
    if id == 0x029 and DEFEAT[msg] then
        local mob = u32(data, 0x08)
        if HIT[mob] then HIT[mob] = nil; TOT.kills = TOT.kills + 1 end
        return
    end
    local k = PT_MSG[msg]
    if not k then return end
    local l, v = PTS[k], u32(data, id == 0x02D and 0x10 or 0x0C)
    l[#l + 1] = {os.clock(), v}
    TOT[k] = TOT[k] + v
end)
local function rate(l)
    local now, sum = os.clock(), 0
    while l[1] and now - l[1][1] > 600 do table.remove(l, 1) end
    if not l[1] or now - l[1][1] <= 29 then return 0 end
    for _, e in ipairs(l) do sum = sum + e[2] end
    return math.floor(sum / (now - l[1][1]) * 3600)
end

-- ---------------------------------------------------------------------------
-- v1.3.0: party DPS by Scoreboard's rules (which action messages count, only while you are in
-- combat, skillchains on their own), over the last 10 minutes instead of since its reset. A
-- pet's damage goes to its owner.
-- ---------------------------------------------------------------------------
local function set(...) local t = {}; for _, v in ipairs({...}) do t[v] = true end; return t end
local LOSES = set(1, 2, 67, 77, 110, 157, 163, 185, 196, 197, 223, 229, 252, 264, 265, 288, 289, 290, 291, 292, 293,
    294, 295, 296, 297, 298, 299, 300, 301, 302, 317, 352, 353, 379, 419, 522, 576, 577, 648, 650, 732, 767, 768, 802)
local GAINS = set(7, 24, 26, 102, 103, 238, 263, 306, 318, 357, 367, 373, 382, 384, 385, 386, 387, 388, 389, 390, 391,
    392, 393, 394, 395, 396, 397, 398, 539, 587, 606, 651, 769, 770)
local WS_DRAIN = set(161, 187, 227, 274, 281)   -- a weapon skill that drains counts as damage
local SC = set(196, 223, 288, 289, 290, 291, 292, 293, 294, 295, 296, 297, 298, 299, 300, 301, 302, 385, 386, 387, 388,
    389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 732, 767, 768, 769, 770)
local SPIKES = set(33, 44, 536)                 -- the attacker loses HP to the target's spikes
local D = {ally = {}, b = {}, idle = os.time()}
local function bucket()
    local m = math.floor(os.clock() / 60)
    local b = D.b[#D.b]
    if not b or b.m ~= m then
        b = {m = m, secs = 0, dmg = {}}
        D.b[#D.b + 1] = b
        while D.b[1].m <= m - 10 do table.remove(D.b, 1) end
        for i, t in pairs(HIT) do if os.clock() - t > 600 then HIT[i] = nil end end
    end
    return b
end
local function hit(name, n)
    local b = bucket()
    b.dmg[name] = (b.dmg[name] or 0) + n
end
local function dps_tick(dt)   -- every second: who is ours, and the fight clock
    local p = windower.ffxi.get_player()
    if not p then D.fight = false; return end
    local dead = p.status == 2 or p.status == 3
    if dead and not D.dead then TOT.deaths = TOT.deaths + 1 end
    D.dead = dead
    local ally = {}
    for _, m in pairs(windower.ffxi.get_party() or {}) do
        if type(m) == 'table' and m.mob and m.mob.id then
            ally[m.mob.id] = m.name
            local pet = (m.mob.pet_index or 0) > 0 and windower.ffxi.get_mob_by_index(m.mob.pet_index)
            if pet then ally[pet.id] = m.name end
        end
    end
    D.ally = ally
    local me = windower.ffxi.get_mob_by_target('me')   -- v1.4.0: walking?
    if me and me.x then
        if D.x and (me.x - D.x) ^ 2 + (me.y - D.y) ^ 2 > 0.25 then D.walk = os.clock() end
        D.x, D.y = me.x, me.y
    end
    D.fight = p.in_combat and true or false
    if D.fight then
        D.idle = os.time()
        local b = bucket()
        b.secs = b.secs + dt
    end
end
windower.register_event('action', function(act)
    if not D.fight or not act or not act.targets then return end
    local who = D.ally[act.actor_id]
    for _, t in pairs(act.targets) do
        local own = D.ally[t.id]
        if (who and not own) or (own and not who) then
            for _, a in pairs(t.actions or {}) do
                if who then
                    if LOSES[a.message] or WS_DRAIN[a.message] then HIT[t.id] = os.clock() end
                    local n = a.param or 0
                    if LOSES[a.message] or (act.category == 3 and WS_DRAIN[a.message]) then hit(who, n)
                    elseif GAINS[a.message] then hit(who, -n) end
                    if a.has_add_effect then
                        local to = SC[a.add_effect_message] and 'Skillchains' or who
                        if LOSES[a.add_effect_message] then hit(to, a.add_effect_param or 0)
                        elseif GAINS[a.add_effect_message] then hit(to, -(a.add_effect_param or 0)) end
                    end
                elseif a.has_spike_effect and SPIKES[a.spike_effect_message] then
                    hit(own, a.spike_effect_param or 0)
                end
            end
        end
    end
end)
local DOING = {[1] = 'fighting', [2] = 'dead', [3] = 'dead', [4] = 'talking', [5] = 'riding', [33] = 'resting', [85] = 'riding'}
local function activity(st)
    return DOING[st] or (os.clock() - (D.walk or -99) < 3 and 'walking') or 'standing'
end
-- ---------------------------------------------------------------------------
-- v1.6.0: the item ids worn now, and as last seen in TP (engaged), at a weapon skill and idle
-- ---------------------------------------------------------------------------
local SLOTS = {'main', 'sub', 'range', 'ammo', 'head', 'neck', 'left_ear', 'right_ear', 'body', 'hands',
               'left_ring', 'right_ring', 'back', 'waist', 'legs', 'feet'}
local GEAR = {}
local function worn()
    local e = windower.ffxi.get_items('equipment')
    if type(e) ~= 'table' then return nil end
    local t, any = {}, false
    for _, s in ipairs(SLOTS) do
        local i, bag = e[s], e[s .. '_bag']
        local it = i and i > 0 and bag and windower.ffxi.get_items(bag, i)
        t[s] = type(it) == 'table' and it.id or 0
        any = any or t[s] > 0
    end
    return any and t or nil
end
local function same_gear(a, b)
    if not (a and b) then return false end
    for _, s in ipairs(SLOTS) do if a[s] ~= b[s] then return false end end
    return true
end
local function gear_status(st)
    local g = worn()
    if g then
        -- the same gear twice in a row (5 s apart): a set, not a swap on its way
        if same_gear(g, GEAR.now) then
            if st == 1 then GEAR.tp, M.at.tp = g, os.time() elseif st == 0 then GEAR.idle, M.at.idle = g, os.time() end
        end
        GEAR.now = g
    end
    return next(GEAR) and GEAR or nil
end
windower.register_event('action', function(act)
    if act and act.category == 3 then
        local p = windower.ffxi.get_player()
        if p and act.actor_id == p.id then GEAR.ws, M.at.ws = worn() or GEAR.ws, os.time() end
    end
end)

-- ---------------------------------------------------------------------------
-- v1.6.0: tells and treasure pool finds, one line each: time|...
-- ---------------------------------------------------------------------------
local function note(file, line)
    local n = me_name()
    local f = n and io.open(DIR .. file .. '_' .. n .. '.txt', 'a')
    if f then f:write(os.time() .. '|' .. line .. '\n'); f:close() end
end
windower.register_event('incoming chunk', function(id, data)
    if id == 0x017 and #data > 0x17 and data:byte(5) == 3 then
        local who = data:sub(0x09, 0x17):match('^%a+')
        local text = data:sub(0x18):match('^[^%z]*') or ''
        if not who or text:lower():match('^aa[~ ]') or text:lower() == 'aa' then return end   -- AA to AA
        local ok, t = pcall(function() return windower.from_shift_jis(windower.convert_auto_trans(text)) end)
        t = (ok and t or text):gsub('[%z\1-\31\127|]', ' ')
        note('tells', who .. '|' .. t)
    elseif id == 0x0D2 and #data >= 0x16 and data:byte(0x16) == 0 then
        local item = u16(data, 0x10)
        if item > 0 and item < 65535 then note('drops', tostring(item)) end
    end
end)

-- ---------------------------------------------------------------------------
-- v1.6.0: the portrait. The camera can't be moved from here, so you turn on the spot: four
-- screenshots a quarter turn apart, then back. The bot finds you in them (you are what changes).
-- ---------------------------------------------------------------------------
local H = {}   -- v1.9.1: the /logout being held: from, started; go = when Bridge sent its own
local function let_go(why)
    if not H.from then return end
    H.from, H.started, H.go = nil, nil, os.clock()
    out('portrait: logging out now' .. (why and ' (' .. why .. ')' or ''))
    windower.send_command('input /logout')
end
local function wants_portrait()
    local p, me = windower.ffxi.get_player(), windower.ffxi.get_mob_by_target('me')
    if not (p and me and me.x) or p.status ~= 0 or D.fight or B.shooting then return nil end
    local job = tostring(p.main_job or '')
    if H.done == p.name .. '|' .. job then return nil end
    -- the bot writes this every few seconds: the time, then who not to wait for
    local f = io.open(DIR .. 'portrait_bot.txt', 'r')
    if not f then return nil end
    local at, skip = tonumber(f:read('*l') or ''), f:read('*a') or ''
    f:close()
    if not at or math.abs(os.time() - at) > 20 or ('\n' .. skip:gsub('\r', '') .. '\n'):find('\n' .. p.name .. '|' .. job .. '\n', 1, true) then return nil end
    for _, fn in ipairs({p.name .. '_' .. job, p.name}) do
        local g = io.open(DIR .. 'portraits/' .. fn .. '.png', 'rb')
        if g then g:close(); return nil end
    end
    return p.name, job
end
windower.register_event('outgoing text', function(text)
    if not tostring(text):lower():match('^%s*/logout%s*$') then return end
    if H.from then return true end   -- asked again while it waits
    if H.go and os.clock() - H.go < 4 then   -- the first one is Bridge's own; a second would cancel it
        if H.sent then return true end
        H.sent = true
        return
    end
    local n, job = wants_portrait()
    if not n then return end
    H.from, H.sent, H.done = os.clock(), nil, n .. '|' .. job
    B.t_in = 0
    local f = io.open(DIR .. 'portrait_ask.txt', 'w')
    if f then f:write(os.time() .. '|' .. n .. '|' .. job .. '\n'); f:close() end
    windower.add_to_chat(207, '[Bridge] A portrait of ' .. n .. ' first, then the logout.')
    return true
end)
windower.register_event('logout', function() H = {} end)

function B.portrait(files, fast)
    local p, me = windower.ffxi.get_player(), windower.ffxi.get_mob_by_target('me')
    local why = not (p and me and me.x) and 'not in the game yet'
        or B.shooting and 'already taking one'
        or p.status ~= 0 and 'not standing idle'
        or D.fight and 'in a fight'
        or os.clock() - (D.walk or -99) < 3 and 'walking'
        or nil
    if why then out('portrait: not now (' .. why .. ')'); let_go(why); return end
    B.shooting = true
    H.started = H.from and true
    local f0, x, y = me.facing or 0, me.x, me.y
    out('portrait: started')
    coroutine.schedule(function()
        local ok = true
        for _, i in ipairs(fast and {2, 3, 1, 0} or {0, 1, 2, 3}) do
            local q, m = windower.ffxi.get_player(), windower.ffxi.get_mob_by_target('me')
            if not q or q.status ~= 0 or not m or (m.x - x) ^ 2 + (m.y - y) ^ 2 > 0.25 then ok = false; break end
            windower.ffxi.turn(f0 + i * math.pi / 2)
            coroutine.sleep(fast and 0.8 or 1)
            if files then windower.send_command('screenshot png hide'); coroutine.sleep(1.2)
            else out('portrait: shot ' .. (i + 1)); coroutine.sleep(fast and 1.2 or 2) end
        end
        if ok then windower.ffxi.turn(f0) end
        B.shooting = nil
        out(ok and 'portrait: done' or 'portrait: stopped (you moved)')
        if H.from then coroutine.sleep(0.5); let_go() end
    end, 0)
end

local function dps_now(me)
    local secs, sum, all = 0, {}, 0
    bucket()
    for _, b in ipairs(D.b) do
        secs = secs + b.secs
        for n, v in pairs(b.dmg) do sum[n] = (sum[n] or 0) + v; all = all + v end
    end
    if secs < 10 or all <= 0 then return nil end
    local l = {}
    for n, v in pairs(sum) do l[#l + 1] = {name = n, dps = math.floor(v / secs + 0.5), pct = math.floor(v * 100 / all + 0.5)} end
    table.sort(l, function(x, y) return x.dps > y.dps end)
    return {party = math.floor(all / secs + 0.5), me = math.floor((sum[me] or 0) / secs + 0.5), secs = math.floor(secs), who = l}
end

-- ---------------------------------------------------------------------------
-- v1.3.0: what AA is doing, from what it says in chat (aa fight / pull / assist / farms)
-- ---------------------------------------------------------------------------
local AA_STOP = {'PARTY: STOP:', 'LOW HP STOP', 'main loop died 5 times', 'You were defeated',
                 'FIGHT mode off', 'fight mode off', 'farm beads stopped'}
-- v1.45.0 (Mark, 01-02 09:22: "the very last line should be added when a farm finishes ... why it stopped and when it
-- stopped"): the farm's own last words. The steps of a pop farm end with such a line too: not those (AA's farm file
-- says that the pop farm runs)
function B.end_file(n) return windower.addon_path .. 'data/farm_end_' .. n .. '.txt' end
function B.farm_end(n)
    if B.ended and B.ended.name == n then return B.ended.at and B.ended or nil end
    B.ended = {name = n}
    local f = io.open(B.end_file(n), 'r')
    if f then
        local at, what, why, got = f:read('*l'), f:read('*l'), f:read('*l'), f:read('*l')
        f:close()
        if tonumber(at) and what and why then B.ended = {name = n, at = tonumber(at), what = what, why = why, got = got or ''} end
    end
    return B.ended.at and B.ended or nil
end
function B.stepping(n)
    local f = io.open(windower.windower_path .. 'addons/autoattack/data/remote/' .. n .. '_farm.txt', 'r')
    local l = f and f:read('*l') or ''
    if f then f:close() end
    local y, m, d, h, i, s, on = l:match('^(%d+)-(%d+)-(%d+) (%d+):(%d+):(%d+) (%a+)')
    return on == 'running' and os.time() - os.time({year = y, month = m, day = d, hour = h, min = i, sec = s}) < 100
        and not l:find('running beads', 1, true)
end
function B.farm_heard(s)
    local n = me_name()
    if not n then return end
    local l = s:match('%[AA%]%s*' .. n .. ': (.+)$') or s:match('%[AA%]%s*(farm tomb stopped.*)$')
    local what, why, got
    if l then
        what, why, got = l:match('^pop farm (.-) stopped %((.*)%) %-%- (.*)$')
        if not what and l:match('^farm beads stopped') then what, why, got = 'beads', 'aa stop or aa farm stop', l:match('stopped %-%- (.*)$') or '' end
        if not what and B.aa and B.aa.what == 'tomb' then
            if l:match('^farm tomb stopped') then what, why = 'tomb', 'aa stop or aa farm stop'
            elseif l:find('not downstairs after 30 min', 1, true) then what, why = 'tomb', 'the party was not downstairs after 30 min'
            elseif l:find('no camps known yet', 1, true) then what, why = 'tomb', 'no camps known yet' end
            if what then got = string.format('%d kills', B.aa.kills or 0) end
        end
        if not what and not B.stepping(n) then what, why, got = l:match('^farm (.-) stopped %((.*)%) %-%- (.*)$') end
    end
    if not what or why:match('^restarting') then return end   -- it goes on by itself
    B.ended = {name = n, at = os.time(), what = what, why = why, got = (got or ''):gsub('%.%s*$', '')}
    local f = io.open(B.end_file(n), 'w')
    if f then f:write(table.concat({B.ended.at, what, why, B.ended.got}, '\n') .. '\n'); f:close() end
end

local function aa_heard(s)
    if not (s:find('[AA]', 1, true) or s:find('[AutoAttack]', 1, true)) then return end
    B.farm_heard(s)
    -- v1.30.0: aa farm tomb: the party's aa fight and aa stop between two camps belong to it
    if s:find(': farm tomb -- you lead', 1, true) or s:find(': farm tomb is running (', 1, true) then
        if not (B.aa and B.aa.what == 'tomb') then B.aa = {mode = 'farm', what = 'tomb', since = os.time(), k0 = TOT.kills, e0 = TOT.ep} end
        return
    end
    if B.aa and B.aa.what == 'tomb' then
        for _, x in ipairs({'farm tomb stopped', 'not downstairs after 30 min', 'no camps known yet', ' loaded -- Zone:'}) do
            if s:find(x, 1, true) then B.aa = nil; return end
        end
        local note = s:match('^%W*%[AA%]%s*' .. (me_name() or '') .. ': (.+)$')   -- its own lines, not a party member's
        if note and not note:match('^lean:') and not note:match('^farm ') and not note:find('stopped', 1, true) then
            B.aa.note = note:gsub(' %(aa farm tomb join.*', ''):sub(1, 160)
            -- v1.34.0
            local x, y = note:match('^camp at %((%-?%d+), (%-?%d+)%) is free')
            if not x then x, y = note:match('^already at a camp %((%-?%d+), (%-?%d+)%)') end
            local w = note:match('^waiting for (.-) to get down')
            if x then B.aa.camp, B.aa.waiting = x .. ', ' .. y, nil
            elseif w then B.aa.waiting = w
            elseif note:find('the next one', 1, true) or note:find('the next camp', 1, true) or note:find('^no open camp') or note:find('^looking for a camp') then B.aa.camp = nil end
            return
        end
        if s:find('PARTY: ', 1, true) or s:find('Auto-attack loop starting', 1, true) or s:find('IGHT mode off', 1, true)
            or s:find('fight mode off', 1, true) or s:find('stopping auto-attack', 1, true) then return end
    end
    for _, x in ipairs(AA_STOP) do if s:find(x, 1, true) then B.aa = nil; return end end
    -- v1.4.0: aa farm beads: "+603 escha beads -- 1206 from 2 dragons (1800/h)." and what it is up to
    local n, d, h = s:match('escha beads %-%- (%d+) from (%d+) dragons? %((%d+)/h%)')
    if n then
        if not (B.aa and B.aa.mode == 'farm') then B.aa = {mode = 'farm', what = 'beads', since = os.time()} end
        B.aa.beads, B.aa.dragons, B.aa.per_hour = tonumber(n), tonumber(d), tonumber(h)
        return
    end
    if B.aa and B.aa.mode == 'farm' and B.aa.what == 'beads' then
        local note = s:match('%[AA%]%s*%a+: (.+)$')
        if note and not note:match('^lean:') and not note:match('^farm ') then B.aa.note = note:sub(1, 160) end
    end
    -- a zone change stops the loop; a farm that goes from zone to zone carries on
    if s:find('stopping auto-attack', 1, true) and not (B.aa and B.aa.mode == 'farm') then B.aa = nil; return end
    if s:match(' farm .- stopped %(') then B.aa = nil; return end
    local function now_doing(mode, what)
        if B.aa and B.aa.mode == mode and (B.aa.what or '') == (what or '') then return end
        B.aa = {mode = mode, what = what, since = os.time()}
    end
    if s:find('PARTY: FIGHT: leader -- pulling', 1, true) then now_doing('fight', nil); return end
    local l = s:match("PARTY: FIGHT: assisting (%a+)'s pulls")
    if l then now_doing('fight', 'with ' .. l); return end
    local f = s:match('%a+: farm (.-) %-%- walking it back and forth') or s:match('%a+: farm (.-) %(Voidwalker')
    if s:find('farm beads -- Domain Invasion dragons', 1, true) then f = 'beads' end
    if f and not f:match('^pop:') then now_doing('farm', f); return end
    local mode, rest = s:match('Auto%-attack loop starting: (%u+) mode(.*)%.%s*$')
    if mode then
        local what = rest:gsub('^:%s*', ''):gsub('^Hunting%s*', ''):gsub('%s+$', '')
        if what == '' then what = nil end
        if B.aa and (B.aa.mode == 'fight' or B.aa.mode == 'farm') and os.time() - B.aa.since < 15 then
            B.aa.what = B.aa.what or what   -- the loop that aa fight / the farm started
        elseif not (B.aa and B.aa.mode == 'farm') then
            now_doing(mode:lower(), what)
        end
    end
end

-- ---------------------------------------------------------------------------
-- v1.3.1: when the Visitant status (Abyssea) ends, os.time(): the buff's own timer when it is
-- believable (as AA v8.40: over 2 h it isn't Visitant's real one), else the game's "wear off
-- in / set to / extended by N minutes" lines, else the end time AA keeps on disk
-- ---------------------------------------------------------------------------
local VISITANT, V = 285, {}
windower.register_event('incoming chunk', function(id, data)
    if id ~= 0x063 or #data < 0xC8 or data:byte(5) ~= 9 then return end
    V.timer = nil
    for i = 1, 32 do
        if u16(data, i * 2 + 6) == VISITANT then
            local now, wrap = os.time(), 0x100000000 / 60   -- the buff clock wraps
            local base = 1009810800 + u32(data, i * 4 + 0x44) / 60
            V.timer = math.floor(base + math.ceil((now - base) / wrap) * wrap)
        end
    end
end)
local function visitant_heard(s)
    if not s:find('isitant status', 1, true) then return end
    local m = tonumber(s:match('wear off in (%d+) minute')) or tonumber(s:match('has been set to (%d+) minute'))
    if m then V.ends = os.time() + m * 60; return end
    m = tonumber(s:match('extended by (%d+) minute'))
    if m and V.ends and V.ends > os.time() then V.ends = math.min(V.ends + m * 60, os.time() + 7200) end
end
local function visitant_end(p)
    local on
    for _, b in ipairs(p.buffs or {}) do if b == VISITANT then on = true end end
    if not on then V.ends = nil; return nil end
    local now = os.time()
    if V.timer and V.timer > now and V.timer - now <= 7300 then return V.timer end
    if V.ends then return V.ends end
    if now >= (V.look or 0) then   -- just (re)loaded
        V.look, V.disk = now + 30, nil
        local f = io.open(windower.windower_path .. 'addons/autoattack/data/nav_' .. p.name .. '.lua', 'r')
        if f then
            V.disk = tonumber((f:read('*a') or ''):match('%["@visitant_end"%] = (%d+)'))
            f:close()
        end
    end
    return V.disk and V.disk > now and V.disk <= now + 7300 and V.disk or nil
end

-- ---------------------------------------------------------------------------
-- v1.5.1: Domain Invasion dragon totals, only as an NPC states them: in a conversation, a line
-- with one dragon, one number and a word that makes it a count. Everything an NPC says with a
-- dragon's name in it is looked at. Kills since that talk are counted
-- apart: an "Overall evaluation" and then escha beads, in the dragon's zone.
-- ---------------------------------------------------------------------------
local DRAGON = {[288] = 'Azi Dahaka', [289] = 'Naga Raja', [291] = 'Quetzalcoatl'}
local ORDER = {'Azi Dahaka', 'Naga Raja', 'Quetzalcoatl'}
local ELVO = {['Affi'] = true, ['Dremi'] = true, ['Shiftrix'] = true}
local COUNTS = {'defeat', 'vanquish', 'slain', 'slay', 'felled', 'conquer', 'victor', 'triumph', 'total', 'tally', 'kill', ' times'}
local NOT_COUNTS = {'minute', 'hour', 'second', 'level', 'point', 'evaluation', 'bead', 'silt', '%%'}
local DR = {t = {}, talk = -99}
local function dr_save()
    local f = DR.name and io.open(DIR .. 'dragons_' .. DR.name .. '.txt', 'w')
    if not f then return end
    f:write('# dragon|total the NPC gave|when (Unix time)|kills since\n')
    for _, d in ipairs(ORDER) do
        local e = DR.t[d]
        if e then f:write(string.format('%s|%d|%d|%d\n', d, e.total or -1, e.at or 0, e.since or 0)) end
    end
    f:close()
end
local function dr_load(name)
    if DR.name == name then return end
    DR.name, DR.t = name, {}
    local f = io.open(DIR .. 'dragons_' .. name .. '.txt', 'r')
    if not f then return end
    for l in f:lines() do
        local d, n, at, since = l:match('^([^#|]+)|(%-?%d+)|(%d+)|(%d+)')
        n = tonumber(n)
        if d then DR.t[d] = {total = n >= 0 and n or nil, at = tonumber(at), since = tonumber(since)} end
    end
    f:close()
end
local function dr_line(l)   -- one line or sentence -> dragon, count
    local dragon
    for _, d in ipairs(ORDER) do
        if l:find(d, 1, true) then if dragon then return end; dragon = d end
    end
    if not dragon then return end
    local n, num = 0, nil
    local bare = l:gsub('(%d),(%d%d%d)', '%1%2')
    for x in bare:gmatch('%d+') do n, num = n + 1, tonumber(x) end
    if n ~= 1 then return end
    local low = bare:lower()
    for _, w in ipairs(NOT_COUNTS) do if low:find(w) then return end end
    if bare:match('^%W*' .. dragon .. '%s*[:x%-]*%s*%d+%W*$') then return dragon, num end   -- "Azi Dahaka: 41"
    for _, w in ipairs(COUNTS) do if low:find(w, 1, true) then return dragon, num end end
end
local function dr_heard(text, s)
    if s:find('[AA]', 1, true) or s:find('[Bridge]', 1, true) or s:find('Unity', 1, true) then return end
    if s:find('Overall evaluation: %d') then DR.eval = os.clock(); return end
    if s:match('You obtain %d+ escha beads') then
        local info = windower.ffxi.get_info()
        local d = info and DRAGON[info.zone]
        if d and DR.name and DR.eval and os.clock() - DR.eval < 60 then
            local e = DR.t[d] or {}
            e.since, DR.t[d], DR.eval = (e.since or 0) + 1, e, nil
            dr_save()
        end
        return
    end
    local p = windower.ffxi.get_player()
    if not p or (p.status ~= 4 and os.clock() - DR.talk > 5) then return end
    if p.status == 4 then DR.talk = os.clock() end
    dr_load(p.name)
    local got
    -- colour (30 / 31) and prompt (127) codes carry a byte that can be a digit ("37" + 127 "1")
    text = tostring(text):gsub('[\30\31\127].', '')
    for l in text:gsub('[\7\r]', '\n'):gsub('([%.!%?]) ', '%1\n'):gmatch('[^\n]+') do
        l = l:gsub('[%z\1-\31\127]', '')
        local d, n = dr_line(l)
        if d then DR.t[d] = {total = n, at = os.time(), since = 0}; got = true end
    end
    if got then dr_save() end
end
local VR = {next = 0, tries = 0, zones = {[288] = true, [289] = true, [291] = true}}
windower.register_event('incoming chunk', function(id, data)
    if id == 0x118 and #data >= 0x50 then VR.money(data) end   -- the currencies: silt and beads
end)
-- v1.23.0: read them without a menu. The first answer (0x034) holds everything: the Register of Deeds
-- the kills, Affi / Dremi / Shiftrix the silt and the tiers bought (half a byte each, in this order).
-- Standing still and idle next to them, Bridge asks like a click does (0x01A), keeps the answer from
-- opening a menu, and says goodbye as "Nothing for now" does (0x05B). Once per visit.
VR.order = {'hp', 'acc', 'def', 'atk', 'macc', 'mdef', 'matk', 'dex', 'str', 'int', 'null', 'killer', 'dt', 'spoils', 'rare', 'luck', 'regen', 'refresh', 'acc2', 'beads2'}
function VR.say(x) windower.add_to_chat(207, '[Bridge] ' .. x) end
VR.nums = {'silt', 'beads', 'kills', 'nms', 'azi', 'naga', 'quetz', 'mireu', 'at_npc', 'at_book'}
VR.dtiers = {1, 5, 10, 20, 40, 60, 80, 100, 160, 240, 360}
VR.info = {   -- name, silt a tier, what unlocks it, counts for tiers 1 to 11 (BG Wiki; the same table is in the bot)
    hp = {'HP/MP', 1200, 'kills', {10, 50, 100, 500, 1000, 5000, 10000, 25000, 50000, 75000, 110000}},
    spoils = {'Spoils', 50000, 'nms', {10, 25, 50, 100, 200, 350, 550, 800, 1100, 1500, 2000}},
    regen = {'Regen', 1500, 'azi', VR.dtiers}, refresh = {'Refresh', 1500, 'naga', VR.dtiers}, acc2 = {'Accuracy++', 1500, 'quetz', VR.dtiers},
    acc = {'Acc/Eva', 600}, def = {'DEF', 600}, atk = {'Attack', 600}, macc = {'M.Acc/M.Eva', 600}, mdef = {'M.Def', 600}, matk = {'M.Atk', 600},
    dex = {'DEX/AGI', 800}, str = {'STR/VIT', 800}, int = {'INT/MND/CHR', 800}, rare = {'Rare Enemy', 1000}, luck = {'Luck', 1000}, killer = {'Killer', 10000}}
function VR.tell(n)   -- //bridge vorseals: all of it in the chat
    local t = VR.status(n)
    if not t then VR.say('vorseals: nothing read yet. Stand next to Affi, Dremi or Shiftrix.'); return end
    local function c(v) local x = string.format('%d', v or 0); local k; repeat x, k = x:gsub('^(%d+)(%d%d%d)', '%1,%2') until k == 0; return x end
    if t.at_book then
        VR.say(string.format('Escha: %s monsters, %s NMs. Azi Dahaka %d, Naga Raja %d, Quetzalcoatl %d, Mireu %d.', c(t.kills), c(t.nms), t.azi or 0, t.naga or 0, t.quetz or 0, t.mireu or 0))
    end
    VR.say(string.format('Silt %s, Escha Beads %s.', c(t.silt), c(t.beads)))
    if not t.tiers then return end
    local own, ready, nxt = {}, {}, {}
    for _, k in ipairs(VR.order) do
        local i, have = VR.info[k], t.tiers[k] or 0
        if i then
            own[#own + 1] = i[1] .. ' ' .. have
            if i[3] and t.at_book then
                local got, up = t[i[3]] or 0, 0
                for _, x in ipairs(i[4]) do if got >= x then up = up + 1 end end
                if up > have then ready[#ready + 1] = string.format('%s tier %d (%s silt)', i[1], up, c((up - have) * i[2])) end
                if i[4][up + 1] then nxt[#nxt + 1] = string.format('%s %d at %s (%s to go)', i[1], up + 1, c(i[4][up + 1]), c(i[4][up + 1] - got)) end
            end
        end
    end
    VR.say('Bought: ' .. table.concat(own, ', ') .. '.')
    if t.up then
        local rest = t.up.rest or 0
        for _, k in ipairs(VR.order) do if not VR.bits[k] then rest = rest - (t.tiers[k] or 0) end end
        if rest > 0 then ready[#ready + 1] = rest .. ' from missions, quests, titles or NMs (his list says which)' end
        VR.say(string.format('Unlocked: %d of 196.', t.up.all))
    end
    VR.say('Ready to buy: ' .. (#ready > 0 and table.concat(ready, ', ') or t.up and 'none' or 'none by kills') .. '.')
    if #nxt > 0 then VR.say('Next: ' .. table.concat(nxt, ', ') .. '.') end
end
local function vr_num(d, at, n)
    local v = 0
    for i = n - 1, 0, -1 do v = v * 256 + (d:byte(at + i) or 0) end
    return v
end
function VR.file(n) return DIR .. 'vorseals_' .. n .. '.txt' end
function VR.load(n)
    if VR.name == n then return VR.t end
    VR.name, VR.t = n, {}
    local f = io.open(VR.file(n), 'r')
    if f then
        for l in f:lines() do local k, v = l:match('^([%w_]+)=(%d+)'); if k then VR.t[k] = tonumber(v) end end
        f:close()
    end
    return VR.t
end
function VR.status(n)
    local t = VR.load(n)
    if not (t.at_npc or t.at_book) then return nil end
    local o = {tiers = t.at_npc and {} or nil}
    for _, k in ipairs(VR.nums) do o[k] = t[k] end
    for _, k in ipairs(VR.order) do if o.tiers then o.tiers[k] = t['t_' .. k] or 0 end end
    o.nm = {}
    for z in pairs(VR.zones) do if t['nm_' .. z] then o.nm[tostring(z)] = t['nm_' .. z] end end
    if t.u_all then o.up = {all = t.u_all, rest = t.u_rest, at = t.at_up}; for k in pairs(VR.bits) do o.up[k] = t['u_' .. k] end end
    return o
end
function VR.learn(name, d)   -- what the first answer says; true when it was one of the two
    local p = windower.ffxi.get_player()
    if not p or #d < 0x28 then return end
    local t, new = VR.load(p.name), {}
    if name == 'Register of Deeds' then
        local dragons = vr_num(d, 21, 4)
        new = {beads = vr_num(d, 9, 2), nms = vr_num(d, 11, 2), kills = vr_num(d, 17, 4), azi = dragons % 1024,
               naga = math.floor(dragons / 1024) % 1024, quetz = math.floor(dragons / 1048576) % 1024, mireu = vr_num(d, 29, 4), at_book = os.time()}
        local z = windower.ffxi.get_info()
        if z and z.zone then new['nm_' .. z.zone] = vr_num(d, 13, 4) end   -- the NMs of this zone, one bit each
        if new.kills < new.nms or new.kills > 9999999 then return end
    elseif ELVO[name] then
        new = {silt = vr_num(d, 13, 4), at_npc = os.time()}
        for i, k in ipairs(VR.order) do
            local b = d:byte(25 + math.floor((i - 1) / 2)) or 0
            new['t_' .. k] = i % 2 == 1 and b % 16 or math.floor(b / 16)
            if new['t_' .. k] > 11 then return end
        end
        if new.silt > 999999999 then return end
    else return end
    if new.at_book then   -- the dragon totals of the Farm DI card, exact
        dr_load(p.name)
        for i, k in ipairs({'azi', 'naga', 'quetz'}) do DR.t[ORDER[i]] = {total = new[k], at = new.at_book, since = 0} end
        dr_save()
    end
    VR.keep(p.name, new)
    return true
end
function VR.keep(n, new)
    local t = VR.load(n)
    for k, v in pairs(new) do t[k] = v end
    local f = io.open(VR.file(n), 'w')
    if f then
        for k, v in pairs(t) do f:write(k .. '=' .. string.format('%d', v) .. '\n') end
        f:close()
    end
end
-- v1.28.0: Domain Points: held, and got since the last reset (0:00 in Japan = 15:00 GMT; 100 a day at most, the
-- game says so after every dragon). From that message, and from the currencies.
VR.D = {}
function VR.dp(n)
    if VR.D.name ~= n then
        VR.D = {name = n}
        local f = io.open(DIR .. 'domain_' .. n .. '.txt', 'r')
        if f then
            for l in f:lines() do local k, v = l:match('^(%a+)=(%d+)'); if k then VR.D[k] = tonumber(v) end end
            f:close()
        end
    end
    return VR.D
end
function VR.dp_set(n, held, today)
    local d = VR.dp(n)
    if d.held == held and d.today == today and d.at and os.time() - d.at < 3600 then return end
    d.held, d.today, d.at = held, today, os.time()
    local f = io.open(DIR .. 'domain_' .. n .. '.txt', 'w')
    if f then f:write(string.format('held=%d\ntoday=%d\nat=%d\n', held, today, d.at)); f:close() end
end
function VR.dp_status(n)
    local d = VR.dp(n)
    if not (d.held and d.at) then return nil end
    local function day(t) return math.floor((t + 32400) / 86400) end
    return {held = d.held, today = day(d.at) == day(os.time()) and d.today or 0, max = 100, reset = (day(os.time()) + 1) * 86400 - 32400}
end
windower.register_event('incoming text', function(text)
    local got = text:match('^%W*You obtain ([%d,]+) escha beads')   -- v1.28.2: the beads of a dragon, at once
    if got then
        local n = me_name()
        local t = n and VR.load(n)
        if t and t.beads and not (VR.got == got and os.clock() - VR.got_at < 3) then
            VR.got, VR.got_at = got, os.clock()
            VR.keep(n, {beads = math.min(50000, t.beads + tonumber((got:gsub(',', ''))))})
        end
        return
    end
    if not text:find('Domain Points Held', 1, true) then return end
    local n = me_name()
    local t = text:gsub(',', '')
    local today, held = t:match('Domain Points Acquired: (%d+)'), t:match('Domain Points Held: (%d+)')
    if n and today and held and t:sub(1, 1) ~= '[' then VR.dp_set(n, tonumber(held), tonumber(today)) end
end)
-- v1.29.0 (Mark, 12-31 03:28: "what about having the BOT post the kill time of the dragon in
-- aa-learnings?"): the last word on the Domain Invasion: Apururu's lines in Unity chat, or the
-- kill seen in its zone. The bot shares it (S.di in the status file).
VR.DI = {[288] = 'Azi Dahaka', [289] = 'Naga Raja', [291] = 'Quetzalcoatl'}
function VR.di_word(boss, stage, spot)
    for _, b in pairs(VR.DI) do
        if b == boss then
            local d = VR.di
            if d and d.boss == boss and d.stage == 'dead' and os.time() - d.at < 300 then return end   -- the same kill
            VR.di = {boss = boss, stage = stage, at = os.time(), spot = spot and spot:match('^%u%-%d+$')}   -- Reisenjima's is ?-?
            return
        end
    end
end
function VR.di_heard(text)
    if not text:find('Apururu', 1, true) and not text:find(' defeats ', 1, true) then return end   -- nearly every line
    local t = text:gsub('[%c\127-\255]', ' '):gsub('%s+', ' ')
    if t:match('^%W*Apururu%W') then
        local b, at = t:match('says that (.-) could appear around (%S*)')
        if b then return VR.di_word(b, 'warn', at) end
        b = t:match('appeared in advance of (.-)!')
        if b then return VR.di_word(b, 'adds', t:match(' to (%S+) in ')) end
        b = t:match('Have you heard of (.-)%?')
        if b then return VR.di_word(b, 'boss', t:match('%((%S+)%)')) end
        b = t:match('naughty%-waughty (.-) in .- is no more')
        if b then return VR.di_word(b, 'dead') end
        return
    end
    if not t:find(' defeats ', 1, true) or t:find('[:%(%)%[<{]') then return end   -- nobody's chat
    local z = windower.ffxi.get_info()
    local b = z and VR.DI[z.zone]
    if b and t:match('^%W*%a+ defeats ' .. b .. '%.') then VR.di_word(b, 'dead') end
end
windower.register_event('incoming text', VR.di_heard)
function VR.world(id)
    local ok, w = pcall(function() return res.servers[id].en end)
    return ok and w or id and tostring(id) or nil
end
-- the charges left on Emporox's Ring (28470, 3 at most): the second byte of what the item carries
function VR.ring(items)
    for _, b in ipairs({'inventory', 'wardrobe', 'wardrobe2', 'wardrobe3', 'wardrobe4', 'wardrobe5', 'wardrobe6', 'wardrobe7', 'wardrobe8', 'satchel', 'sack', 'case'}) do
        local t = items[b]
        if type(t) == 'table' then
            for i = 1, (t.max or 80) do
                local it = t[i]
                if type(it) == 'table' and it.id == 28470 then
                    local c = type(it.extdata) == 'string' and it.extdata:byte(2)
                    return c and c <= 3 and c or -1
                end
            end
        end
    end
end
function VR.money(d)   -- the currencies came: beads and silt, wherever you are
    local n = me_name()
    if n and #d >= 0x8C then
        local held, today = vr_num(d, 0x85, 4), vr_num(d, 0x89, 4)
        if held < 1000000 and today <= 1000 then VR.dp_set(n, held, today) end
    end
    local t = n and VR.load(n)
    if not t or not t.at_npc then return end
    local beads, silt = vr_num(d, 0x4B, 2), vr_num(d, 0x4D, 4)
    if beads <= 50000 and silt <= 1000000000 and (beads ~= t.beads or silt ~= t.silt) then VR.keep(n, {beads = beads, silt = silt}) end
end
-- v1.24.0: what is unlocked. The answer (0x05C) to choice 8, which the game itself sends on the way to the
-- list: from byte 9 one bit for each tier unlocked, 192 of them (then the zone's own). HP 11 bits from 2 on;
-- from 91 on Spoils, Regen, Refresh, Escha Beads+ (it seems), Accuracy++. The others lie mixed: only their sum
-- is known. 12-31: 85 bits, 85 tiers bought and none left to buy in the list.
VR.bits = {hp = 2, spoils = 91, regen = 102, refresh = 113, beads2 = 124, acc2 = 135}
function VR.unlocks(d)
    local n = me_name()
    if not n or #d < 32 then return end
    local function count(from, to)
        local c = 0
        for i = from, to do if math.floor((d:byte(9 + math.floor(i / 8)) or 0) / 2 ^ (i % 8)) % 2 == 1 then c = c + 1 end end
        return c
    end
    local new, known = {u_all = count(0, 191), at_up = os.time()}, 0
    for k, from in pairs(VR.bits) do new['u_' .. k] = count(from, from + 10); known = known + new['u_' .. k] end
    new.u_rest = new.u_all - known
    local old = VR.load(n).u_all
    if old ~= new.u_all then   -- to learn which bit is which
        local f = io.open(DIR .. 'vorseals_' .. n .. '_unlocks.txt', 'a')
        if f then
            local l = {}
            for _, k in ipairs(VR.order) do l[#l + 1] = k .. ' ' .. tostring(VR.t['t_' .. k]) end
            f:write(string.format('%s %d %s bought: %s\n', os.date('%Y-%m-%d %H:%M:%S'), new.u_all, (d:sub(9):gsub('.', function(c) return string.format('%02X', c:byte()) end)), table.concat(l, ', '))); f:close()
        end
    end
    VR.keep(n, new)
end
function VR.w2(n) return string.char(n % 256, math.floor(n / 256) % 256) end
function VR.w4(n) return VR.w2(n % 65536) .. VR.w2(math.floor(n / 65536)) end
-- v1.26.0 (12-31 01:52: Mark clicked the book while Bridge was reading; the two talks overlapped, Dremi's was
-- never closed and the character stayed "in a menu"): one talk at a time, each step only after the server
-- closed the one before (0x052), never while someone is about to click, and what stays open gets closed.
VR.busy, VR.since, VR.mine = -99, 0, 0   -- mine: packets of ours on their way out; busy: the last click or choice of anyone; since: when you came into the zone
function VR.ask(m)
    VR.wait = {id = m.id, index = m.index, name = m.name, at = os.clock()}
    VR.mine = VR.mine + 1
    windower.packets.inject_outgoing(0x01A, string.char(0x1A, 0x0E, 0, 0) .. VR.w4(m.id) .. VR.w2(m.index) .. ('\0'):rep(18))
end
function VR.choose(w, choice)   -- a choice the way the game sends it on its own; nil = "Nothing for now", the end
    VR.mine = VR.mine + 1
    windower.packets.inject_outgoing(0x05B, string.char(0x5B, 0x0A, 0, 0) .. VR.w4(w.id) .. (choice and VR.w4(choice) or string.char(0, 0, 0, 0x40)) ..
        VR.w2(w.index) .. string.char(choice and 1 or 0, 0) .. w.zone .. w.menu)
    w.step, w.at = choice, os.clock()
end
function VR.bye(ok)   -- closed for good when the server's 0x052 comes
    local w = VR.wait
    VR.choose(w, nil)
    w.closing, w.after = true, nil
    VR.tries, VR.done[w.name] = 0, os.clock()
    if VR.loud then VR.say('vorseals: ' .. w.name .. (ok and ' read.' or ' answered, but not as expected.')) end
end
function VR.free(w)   -- the server or the game still holds that talk: close it on both sides
    local x = '\0\0\0\0'
    windower.packets.inject_incoming(0x052, x .. '\0\0\0\0')
    windower.packets.inject_incoming(0x052, x .. '\1\0\0\0')
    windower.packets.inject_incoming(0x052, x .. '\2' .. w.menu .. '\0')
    windower.packets.inject_incoming(0x052, x .. '\1\0\0\0')
    VR.choose(w, nil)
end
windower.register_event('incoming chunk', function(id, data, _, injected)
    if injected or (id ~= 0x034 and id ~= 0x032 and id ~= 0x033 and id ~= 0x05C and id ~= 0x052) then return end
    local w = VR.wait
    if id == 0x052 then
        if not w then return end
        if w.closing then VR.wait, VR.open = nil, nil
        elseif w.after then local f = w.after; w.after = nil; f() end
        return
    end
    if id == 0x05C then
        if w and w.step then   -- 14, then 8, as the game does
            if w.step == 14 then w.after = function() VR.choose(w, 8) end
            else VR.unlocks(data); w.after = function() VR.bye(true) end end
            w.at = os.clock()
            return true
        end
        if VR.eight then VR.eight = nil; VR.unlocks(data) end
        return
    end
    if w and not w.menu and vr_num(data, 5, 4) == w.id and os.clock() - w.at < 12 then   -- the answer to our own question
        local at = id == 0x034 and 43 or 11
        w.zone, w.menu = data:sub(at, at + 1), data:sub(at + 2, at + 3)
        VR.open = w
        local ok = id == 0x034 and VR.learn(w.name, data)
        if ok and ELVO[w.name] then VR.choose(w, 14) else VR.bye(ok) end
        return true   -- no menu
    end
    -- a talk of yours begins: nothing more from us; what we had open is closed once you are done
    VR.yours, VR.busy, VR.wait = true, os.clock(), nil
    if id ~= 0x034 then return end
    local m = windower.ffxi.get_mob_by_index(vr_num(data, 41, 2))
    local z = windower.ffxi.get_info()
    if m and z and VR.zones[z.zone] and (ELVO[m.name] or m.name == 'Register of Deeds') and VR.learn(m.name, data) then VR.done[m.name] = os.clock() end
end)
windower.register_event('outgoing chunk', function(id, data, _, injected)
    if id ~= 0x01A and id ~= 0x05B then return end
    if injected and VR.mine > 0 then VR.mine = VR.mine - 1; return end   -- ours, not another addon's
    if id == 0x01A and vr_num(data, 11, 2) ~= 0 then return end
    VR.busy = os.clock()   -- you, or another addon
    if id == 0x01A then
        if VR.wait and not VR.wait.menu then VR.wait = nil end   -- that answer is yours
        return
    end
    if data:byte(15) == 0 then VR.yours = nil end   -- your last choice, not one the game sends in between
    if injected then return end
    local m, z = windower.ffxi.get_mob_by_index(vr_num(data, 13, 2)), windower.ffxi.get_info()
    VR.eight = m and z and VR.zones[z.zone] and ELVO[m.name] and vr_num(data, 9, 4) == 8 or nil
end)
VR.done = {}
windower.register_event('zone change', function()
    VR.done, VR.wait, VR.open, VR.yours, VR.tries, VR.loud, VR.stuck = {}, nil, nil, nil, 0, nil, nil
    VR.since, VR.busy = os.clock(), os.clock()
end)
-- AutoAttack at work (a farm, a fight, pulling): it talks to these NPCs itself, for the Elvorseal. 12-31, 02:01:
-- both at once, and the bead farm hung at Shiftrix.
function VR.working()
    if B.aa and B.aa.mode then return true end
    local n = me_name()
    local f = n and io.open(windower.windower_path .. 'addons/autoattack/data/remote/' .. n .. '_farm.txt', 'r')
    local l = f and f:read('*l') or ''
    if f then f:close() end
    local y, mo, d, h, mi, sec = l:match('^(%d+)-(%d+)-(%d+) (%d+):(%d+):(%d+) running')
    return y ~= nil and math.abs(os.time() - os.time({year = y, month = mo, day = d, hour = h, min = mi, sec = sec})) < 300
end
function VR.tick(now)
    if now < VR.next then return end
    VR.next = now + 0.5
    local z, p = windower.ffxi.get_info(), windower.ffxi.get_player()
    if not (z and p and VR.zones[z.zone]) then return end
    local w = VR.wait
    if w then
        if w.closing then
            if now - w.at > 3 then VR.wait = nil end   -- not confirmed: VR.open stays, and is looked after below
        elseif w.menu then
            if now - w.at > 5 then VR.bye(true) end    -- what came so far is kept
        elseif now - w.at > 12 then
            VR.wait, VR.tries, VR.next = nil, VR.tries + 1, now + 30
            if VR.loud then VR.say('vorseals: no answer.') end
        end
        return
    end
    if VR.open and not VR.yours then   -- ours may still be open: the character stands there "in a menu"
        if p.status ~= 4 then
            VR.stuck = nil
            if now - VR.open.at > 15 then VR.open = nil end
        else
            VR.stuck = VR.stuck or now
            if now - VR.stuck > 2 then
                VR.free(VR.open)
                VR.freed = (VR.freed or 0) + 1
                VR.say('vorseals: ' .. VR.open.name .. ' was still open; closed.')
                VR.stuck = nil
                if VR.freed >= 3 then VR.open, VR.freed = nil, nil end
            end
        end
        return
    end
    if VR.tries >= 3 and not VR.loud then return end
    local me, t = windower.ffxi.get_mob_by_target('me'), windower.ffxi.get_mob_by_target('t')
    if not me then return end
    if VR.x ~= me.x or VR.y ~= me.y or p.status ~= 0 or z.menu_open then VR.x, VR.y, VR.still = me.x, me.y, now; return end
    if Z.step or now - (VR.still or now) < (VR.loud and 0.5 or 4) or now - VR.busy < 5 or now - VR.since < (VR.loud and 5 or 20) then return end
    if not VR.loud and t and (ELVO[t.name] or t.name == 'Register of Deeds') then return end   -- about to be clicked
    if VR.working() then
        VR.next = now + 5
        if VR.loud then VR.loud = nil; VR.say('vorseals: AutoAttack is at work; read them when it is done.') end
        return
    end
    for _, n in ipairs({'Register of Deeds', 'Affi', 'Dremi', 'Shiftrix'}) do
        if not VR.done[n] then   -- once a visit
            local m = windower.ffxi.get_mob_by_name(n)
            if m and m.id and m.index and m.valid_target ~= false and (m.distance or 999) < 30 then VR.ask(m); return end
        end
    end
    VR.loud = nil
end
windower.register_event('prerender', function() VR.tick(os.clock()) end)
local function dr_status(name)
    dr_load(name)
    local l = {}
    for _, d in ipairs(ORDER) do
        local e = DR.t[d]
        if e and e.total then l[#l + 1] = {name = d, total = e.total, at = e.at, since = e.since or 0} end
    end
    return #l > 0 and l or nil
end

-- ---------------------------------------------------------------------------
-- v1.18.0: Ruspix's plate. 72000 = full; it gets 1 s for each 5 s you could have entered Sortie
-- (20 h after the last entry) and didn't, booked when you enter: "Your Ruspix's plate receives N
-- seconds ... It currently has M seconds remaining." (M = what is in it). Traded to Ruspix it starts
-- again with the time since the last entry (12-24: entered 23:34:06, traded 00:35:19, 3677 s in it).
-- data/plates/<name>.txt: charge, entered. Worked out from Shadowhammer's logs, 12-05 to 12-26.
-- ---------------------------------------------------------------------------
local PL = {}
function PL.file(n) return DIR .. 'plates/' .. n .. '.txt' end
function PL.read(n)
    local f, t = io.open(PL.file(n), 'r'), {}
    if f then
        for l in f:lines() do local k, v = l:match('^(%a+)=(%d+)'); if k then t[k] = tonumber(v) end end
        f:close()
    end
    return t
end
function PL.save(n, t)
    local d = DIR .. 'plates/'
    if windower.create_dir and not (windower.dir_exists and windower.dir_exists(d)) then pcall(windower.create_dir, d) end
    local f = io.open(PL.file(n), 'w')
    if not f then return end
    for _, k in ipairs({'charge', 'entered', 'moggot', 'moglost', 'mogready'}) do if t[k] then f:write(k .. '=' .. math.floor(t[k]) .. '\n') end end
    f:close()
end
-- v1.46.0 (Mark, 01-02 09:52: "an Odyssey row that shows the Moglophone timer"): the next one comes 20 h after the last
-- one was picked up, not after it was used (Shadowhammer's log, 03-15: in at 23:30 with an older one, out after
-- midnight, and a new one at once). moggot / moglost: picked up / used; mogready: as the Pilgrim Moogle says it
-- ("another 20 hours", rounded up), when the pick-up wasn't seen
function PL.mog(text)
    local s = text:gsub('[\30\31].', ''):gsub('[%z\1-\31\127]', ''):gsub('^%W*%d%d:%d%d:%d%d%W*', '')
    local n = me_name()
    if not n then return end
    local t = PL.read(n)
    if s:match('^%W*Obtained key item: [Mm]oglophone%.') then t.moggot, t.mogready = os.time(), nil
    elseif s:match('^%W*Lost key item: [Mm]oglophone%.') then t.moglost = os.time()
    else
        local h = tonumber(s:match("^%W*Pilgrim Moogle : It'll be another (%d+) hours? before I can give you another"))
        if not h or t.moggot and os.time() - t.moggot < 72000 then return end
        t.mogready = os.time() + h * 3600
    end
    PL.save(n, t)
end
function PL.has_mog()   -- the key item itself, looked at every 30 s
    if not PL.mog_t or os.clock() - PL.mog_t >= 30 then
        PL.mog_t, PL.mog_has = os.clock(), false
        for _, k in pairs(windower.ffxi.get_key_items and windower.ffxi.get_key_items() or {}) do if k == 3212 then PL.mog_has = true end end
    end
    return PL.mog_has
end
function PL.heard(text)
    if text:find('oglophone', 1, true) or text:find('Pilgrim Moogle', 1, true) then PL.mog(text); PL.mog_t = nil end
    if not text:find('plate', 1, true) then return end
    local s = text:gsub('[\30\31].', ''):gsub('[%z\1-\31\127]', '')
    local n = me_name()
    if not n or s:find('[', 1, true) == 1 then return end
    local m = s:match("Your Ruspix's plate receives %d+ seconds .- currently has (%d+) seconds")
    local full = s:find("Your Ruspix's plate is currently full", 1, true)
    if m or full then
        local t = PL.read(n)
        t.charge = m and math.min(72000, tonumber(m)) or 72000
        PL.save(n, t)
    elseif s:find("Your shiny Ra'Kaznarian plate loses its potency", 1, true) then   -- into Sortie
        local t = PL.read(n)
        t.entered = os.time()
        PL.save(n, t)
    elseif s:find("Your dull Ra'Kaznarian plate's power returns", 1, true) then
        local i = windower.ffxi.get_info()
        if i and i.zone == 281 then   -- Leafallia: traded to Ruspix (elsewhere: the 20 h are over)
            local t = PL.read(n)
            t.charge = t.entered and math.max(0, math.min(72000, os.time() - t.entered)) or 0
            PL.save(n, t)
        end
    end
end

-- what the addons say after a command
windower.register_event('incoming text', function(text)
    local s = tostring(text or ''):gsub('[%z\1-\31\127]', '')
    aa_heard(s)
    visitant_heard(s)
    dr_heard(text or '', s)
    Z.heard(s)
    PL.heard(tostring(text or ''))
    if U.heard then U.heard(s) end
    if R.heard then R.heard(s) end
    if os.clock() > B.echo then return end
    if s:find('[AA]', 1, true) or s:find('GardenHelper', 1, true) or s:find('MuleLogger', 1, true)
       or s:find('GearSwap', 1, true) or s:find('Bridge', 1, true) or s:find('findAll', 1, true) then out('  ' .. s) end
end)

-- JSON (small)
local function esc(s) return (tostring(s):gsub('[%c"\\]', function(c) return c == '"' and '\\"' or c == '\\' and '\\\\' or string.format('\\u%04x', c:byte()) end)) end
local function json(v, ind)
    ind = ind or ''
    local t = type(v)
    if t == 'nil' then return 'null'
    elseif t == 'boolean' then return v and 'true' or 'false'
    elseif t == 'number' then return (v ~= v or v == math.huge or v == -math.huge) and 'null' or (v == math.floor(v) and string.format('%d', v) or string.format('%.2f', v))
    elseif t == 'string' then return '"' .. esc(v) .. '"'
    elseif t == 'table' then
        local n = #v
        local ind2 = ind .. '  '
        local parts = {}
        if n > 0 or next(v) == nil then
            for i = 1, n do parts[#parts + 1] = ind2 .. json(v[i], ind2) end
            return #parts == 0 and '[]' or ('[\n' .. table.concat(parts, ',\n') .. '\n' .. ind .. ']')
        end
        local keys = {}
        for k in pairs(v) do keys[#keys + 1] = tostring(k) end
        table.sort(keys)
        for _, k in ipairs(keys) do parts[#parts + 1] = ind2 .. '"' .. esc(k) .. '": ' .. json(v[k], ind2) end
        return '{\n' .. table.concat(parts, ',\n') .. '\n' .. ind .. '}'
    end
    return 'null'
end

local STATUS_TXT = {[0] = 'idle', [1] = 'engaged', [2] = 'dead', [3] = 'dead', [4] = 'event', [5] = 'chocobo', [33] = 'resting', [85] = 'mount'}

local function count_item(items, id)
    local n = 0
    for _, bag in ipairs({'inventory'}) do
        local b = items[bag]
        if type(b) == 'table' then
            for i = 1, (b.max or 80) do local it = b[i]; if type(it) == 'table' and it.id == id then n = n + (it.count or 0) end end
        end
    end
    return n
end

-- v1.10.0: "4298:3,5759:12": the main inventory without what is worn or in a bazaar; the pool
local function id_list(t, pool)
    local n, order = {}, {}
    if type(t) ~= 'table' then return '' end
    local function put(id, c)
        if not id or id == 0 or id == 65535 then return end
        if not n[id] then n[id] = 0; order[#order + 1] = id end
        n[id] = n[id] + (c or 1)
    end
    if pool then for _, it in pairs(t) do if type(it) == 'table' then put(it.item_id, it.count) end end
    else for i = 1, (t.max or 80) do local it = t[i]; if type(it) == 'table' and (it.status or 0) == 0 then put(it.id, it.count) end end end
    local s = {}
    for _, id in ipairs(order) do s[#s + 1] = id .. ':' .. n[id] end
    return table.concat(s, ',')
end

local id_list_all
function id_list_all(t)   -- the worn ones too
    local n, order = {}, {}
    for i = 1, t.max or 80 do
        local it = t[i]
        if type(it) == 'table' and (it.id or 0) > 0 and it.id < 65535 then
            if not n[it.id] then n[it.id] = 0; order[#order + 1] = it.id end
            n[it.id] = n[it.id] + (it.count or 1)
        end
    end
    table.sort(order)
    for k, id in ipairs(order) do order[k] = id .. ':' .. n[id] end
    return table.concat(order, ',')
end
-- v1.33.0: get_items() builds a table for every slot of all 16 bags. That is needed twice a minute, for the
-- ring; in between only the inventory, the treasure pool and the gil are asked for.
function M.items()
    local now, get = os.clock(), windower.ffxi.get_items
    if M.ring_t and now - M.ring_t < 30 then
        local inv, pool, gil = get(0), get('treasure'), get('gil')
        if type(inv) == 'table' and inv.max and type(pool) == 'table' and type(gil) == 'number' then
            return {inventory = inv, treasure = pool, gil = gil, ring = M.ring}
        end
    end
    local all = get() or {}
    M.ring, M.ring_t = VR.ring(all), now
    return {inventory = all.inventory, treasure = all.treasure, gil = all.gil, ring = M.ring}
end
-- v1.36.0 (Mark, 12-31 20:12: "a list of memory per per add-on"): Windower writes that list to its console, and
-- the console to console.log, where the bot reads it.
-- v1.37.0 (Mark, 20:33: no list on Scracheebrat's card): that file is off unless init.txt has console_log 1, so
-- it is turned on first. Where it is on already this changes nothing.
function M.ask_memory()
    local now = os.clock()
    M.mem_next = M.mem_next or now + 60
    if now < M.mem_next then return end
    M.mem_next = now + 1800
    windower.send_command('console_log 1; wait 1; lua memory')
end
local function build_status()
    local p = windower.ffxi.get_player()
    if not p then return nil end
    local info = windower.ffxi.get_info() or {}
    local me = windower.ffxi.get_mob_by_target('me')
    local t = windower.ffxi.get_mob_by_target('t')
    local items = M.items()
    local z = info.zone and res.zones[info.zone]
    local S = {
        updated = os.time(),
        updated_text = os.date('%Y-%m-%d %H:%M:%S'),
        version = _addon.version,   -- v1.6.2
        name = p.name,
        job = string.format('%s%s/%s%s', tostring(p.main_job or '?'), tostring(p.main_job_level or ''), tostring(p.sub_job or '-'), tostring(p.sub_job_level or '')),
        hp = p.vitals and p.vitals.hp, max_hp = p.vitals and p.vitals.max_hp, hpp = p.vitals and p.vitals.hpp,
        mp = p.vitals and p.vitals.mp, max_mp = p.vitals and p.vitals.max_mp, mpp = p.vitals and p.vitals.mpp,
        tp = p.vitals and p.vitals.tp,
        activity = activity(p.status),   -- v1.4.0
        status = STATUS_TXT[p.status] or tostring(p.status),
        zone = z and z.en or tostring(info.zone), zone_id = info.zone,
        pos = me and me.x and {x = math.floor(me.x * 10 + 0.5) / 10, y = math.floor(me.y * 10 + 0.5) / 10, z = math.floor((me.z or 0) * 10 + 0.5) / 10} or nil,
        target = t and {name = t.name, hpp = t.hpp, distance = t.distance and math.floor(math.sqrt(t.distance) * 10 + 0.5) / 10, claimed = (t.claim_id or 0) ~= 0} or nil,
        gil = items.gil,
        inventory = items.inventory and string.format('%d/%d', (items.inventory.count or 0), (items.inventory.max or 0)) or nil,
        prism_powder = count_item(items, 4164), silent_oil = count_item(items, 4165),
        red_curry = count_item(items, 5759) + count_item(items, 5765),   -- v1.9.4: the bun and its +1
        reraise3 = count_item(items, 6697), instant_warp = count_item(items, 4181),
        counteragent = info.zone == 215 and count_item(items, 2952) or nil,   -- v1.40.0: M. Counteragent, Abyssea Attohwa
    }
    S.bag, S.pool = id_list(items.inventory), id_list(items.treasure, true)
    local buffs = {}
    for _, b in ipairs(p.buffs or {}) do local r = res.buffs[b]; if r and b ~= 255 then buffs[#buffs + 1] = r.en end end
    S.buffs = buffs
    local party = {}
    local pt = windower.ffxi.get_party() or {}
    for _, k in ipairs({'p1', 'p2', 'p3', 'p4', 'p5'}) do
        local m = pt[k]
        if type(m) == 'table' and m.name then party[#party + 1] = {name = m.name, hpp = m.hpp, mpp = m.mpp, tp = m.tp,
            trust = m.mob and (m.mob.is_npc or m.mob.id >= 0x1000000) and true or nil,   -- v1.7.0
            away = m.zone and info.zone and m.zone ~= info.zone and true or nil} end
    end
    S.party = party
    local okm, cs = pcall(windower.packets.last_incoming, 0x061)   -- v1.7.0: character stats, 0x65 = master level
    if okm and type(cs) == 'string' and #cs >= 0x66 then S.ml = cs:byte(0x66) end
    -- v1.34.0: how far the next Master Level is: from that packet, and what came in since it
    if okm and type(cs) == 'string' and #cs >= 0x70 then
        local have, need = u32(cs, 0x68), u32(cs, 0x6C)
        if M.ep_have ~= have or M.ep_need ~= need then M.ep_have, M.ep_need, M.ep_at = have, need, TOT.ep end
        if need > 0 then S.exemplar = {have = math.min(need, have + TOT.ep - M.ep_at), need = need} end
    end
    if B.aa and B.aa.what == 'tomb' then B.aa.kills, B.aa.ep = TOT.kills - B.aa.k0, TOT.ep - B.aa.e0 end
    S.mog_house = info.mog_house or nil
    S.shutdown, S.shutdown_failed = Z.step, Z.failed
    S.addons = U.status()
    S.rates = {ep = rate(PTS.ep), cp = rate(PTS.cp), xp = rate(PTS.xp)}   -- v1.3.0
    S.dps = dps_now(p.name)
    S.totals = TOT
    S.dragons = dr_status(p.name)   -- v1.5.1
    S.vorseals = VR.status(p.name)   -- v1.23.0
    S.domain, S.emp_ring = VR.dp_status(p.name), items.ring   -- v1.28.0
    M.ask_memory()
    S.di, S.world = VR.di, VR.world(info.server)   -- v1.29.0
    S.gear, S.ffxi_path = gear_status(p.status), windower.ffxi_path   -- v1.6.0
    S.aa, S.gear_at = B.aa, M.at
    S.farm_end = B.farm_end(p.name)   -- v1.45.0
    S.moglophone = PL.has_mog()   -- v1.46.0
    S.visitant_end = visitant_end(p)   -- v1.3.1
    S.idle = os.time() - D.idle
    -- AA's farm status (written by AutoAttack v9.14+)
    local f = io.open(windower.windower_path .. 'addons/autoattack/data/remote/' .. p.name .. '_farm.txt', 'r')
    if f then
        local farm = {}
        for l in f:lines() do farm[#farm + 1] = l end
        f:close()
        S.aa_farm = farm
    end
    return S
end

local function write_status()
    local S = build_status()
    if not S then return end
    local f = io.open(DIR .. 'status/' .. S.name .. '.json', 'w')
    if f then f:write(json(S) .. '\n'); f:close() end
end

-- v1.3.0: another character's numbers are not this one's
windower.register_event('logout', function()
    PTS.ep, PTS.cp, PTS.xp, D.b, D.fight, B.aa = {}, {}, {}, {}, false, nil
    TOT = {sid = os.time(), kills = 0, ep = 0, cp = 0, xp = 0, deaths = 0}
    M.ep_have = nil
    HIT, D.dead, GEAR, M.at = {}, nil, {}, {}
    V.timer, V.ends, V.disk, V.look = nil, nil, nil, nil
    D.idle = os.time()
end)

windower.register_event('load', function() mkdirs(); B.ready = os.clock() + 5 end)

windower.register_event('prerender', function()
    local now = os.clock()
    if not B.ready or now < B.ready then return end
    if now >= (B.t_dps or 0) then
        dps_tick(math.min(now - (B.t_last or now), 5))
        B.t_dps, B.t_last = now + 1, now
    end
    if H.from and now - H.from > (H.started and 16 or 6) then let_go('the pictures took too long') end
    U.tick(now)
    R.tick(now)
    M.tick(now)
    if now >= B.t_st then B.t_st = now + 5; write_status() end
    if not B.busy and now >= B.t_in then
        B.t_in = now + (H.from and 0.3 or 2)
        local lines, p = read_inbox()
        if lines then run(lines, p) end
    end
end)


-- ---------------------------------------------------------------------------
-- v1.1.0: //bridge update -- from github.com/thrydwolfvalefor/bridge (as AA's aa update):
-- the newest commit on main (GitHub API, so the files are never minutes old), its
-- manifest.txt (version=, file=<name> <bytes>), every file downloaded and checked (size,
-- .lua files must load, Bridge.lua must carry the manifest's version), only then written;
-- the old ones kept in backups/<old version>/. Then Bridge reloads itself.
-- ---------------------------------------------------------------------------
local REPO = 'thrydwolfvalefor/bridge'
local function say(s) windower.add_to_chat(207, '[Bridge] ' .. s) end
local function http_get(url, extra)
    local ok_https, https = pcall(require, 'ssl.https')
    if not ok_https then return nil, 'Windower is missing ssl.https (LuaSec)' end
    local ltn12 = require('ltn12')
    https.TIMEOUT = 15
    local body = {}
    local hdr = {['User-Agent'] = 'Bridge/' .. _addon.version, ['Cache-Control'] = 'no-cache'}
    for k, v in pairs(extra or {}) do hdr[k] = v end
    local ok, r, code = pcall(https.request, {url = url, sink = ltn12.sink.table(body), headers = hdr})
    if not ok then return nil, tostring(r) end
    if not r then return nil, tostring(code) end
    if code ~= 200 then return nil, 'HTTP ' .. tostring(code) end
    return table.concat(body)
end
local function vcmp(a, b)
    local pa, pb = {}, {}
    for n in tostring(a):gmatch('%d+') do pa[#pa + 1] = tonumber(n) end
    for n in tostring(b):gmatch('%d+') do pb[#pb + 1] = tonumber(n) end
    for i = 1, math.max(#pa, #pb) do
        local x, y = pa[i] or 0, pb[i] or 0
        if x ~= y then return x < y and -1 or 1 end
    end
    return 0
end
local function update_base()
    local sha = http_get('https://api.github.com/repos/' .. REPO .. '/commits/main', {Accept = 'application/vnd.github.sha'})
    sha = sha and sha:match('^%s*(%x+)%s*$')
    if sha and #sha >= 7 then return 'https://raw.githubusercontent.com/' .. REPO .. '/' .. sha .. '/' end
    return 'https://raw.githubusercontent.com/' .. REPO .. '/main/'
end
local function read_manifest(base)
    local m, e = http_get(base .. 'manifest.txt')
    if not m then return nil, 'manifest.txt: ' .. tostring(e) end
    local M = {files = {}}
    for line in m:gmatch('[^\r\n]+') do
        local v = line:match('^version=(%S+)')
        if v then M.version = v end
        local f, n = line:match('^file=(%S+)%s+(%d+)')
        if f then M.files[#M.files + 1] = {name = f, size = tonumber(n)} end
    end
    if not M.version or #M.files == 0 then return nil, 'manifest.txt has no version / files' end
    return M
end
function B.update(check_only)
    local base = update_base()
    local M, e = read_manifest(base)
    if not M then say('update: ' .. tostring(e)); return end
    local c = vcmp(_addon.version, M.version)
    if c >= 0 then say(string.format('up to date (v%s; GitHub has v%s).', _addon.version, M.version)); return end
    if check_only then say(string.format('v%s is on GitHub (you have v%s) -- //bridge update gets it.', M.version, _addon.version)); return end
    say(string.format('updating v%s -> v%s (%d file%s)...', _addon.version, M.version, #M.files, #M.files == 1 and '' or 's'))
    local got = {}
    for _, f in ipairs(M.files) do
        local body, e2 = http_get(base .. f.name)
        if not body then say('update stopped: ' .. f.name .. ': ' .. tostring(e2) .. ' -- nothing changed.'); return end
        if f.size and #body ~= f.size then say(string.format('update stopped: %s is %d bytes, the manifest says %d -- nothing changed.', f.name, #body, f.size)); return end
        if f.name:match('%.lua$') then
            local fn, le = loadstring(body)
            if not fn then say('update stopped: ' .. f.name .. ' does not load (' .. tostring(le) .. ') -- nothing changed.'); return end
        end
        if f.name == 'Bridge.lua' and not body:find("_addon.version = '" .. M.version .. "'", 1, true) then
            say('update stopped: Bridge.lua is not v' .. M.version .. ' -- nothing changed.'); return
        end
        got[#got + 1] = {name = f.name, body = body}
    end
    local bk = windower.addon_path .. 'backups/v' .. _addon.version .. '/'
    for _, d in ipairs({windower.addon_path .. 'backups/', bk}) do
        if windower.create_dir and not (windower.dir_exists and windower.dir_exists(d)) then pcall(windower.create_dir, d) end
    end
    for _, g in ipairs(got) do
        local old = io.open(windower.addon_path .. g.name, 'rb')
        if old then
            local s = old:read('*a'); old:close()
            local b = io.open(bk .. g.name, 'wb'); if b then b:write(s); b:close() end
        end
        local w = io.open(windower.addon_path .. g.name, 'wb')
        if not w then say('update: could not write ' .. g.name .. ' (the old files are in backups/v' .. _addon.version .. ').'); return end
        w:write(g.body); w:close()
    end
    say(string.format('v%s installed (old files in backups/v%s) -- reloading Bridge.', M.version, _addon.version))
    out('updated to v' .. M.version)
    coroutine.schedule(function() windower.send_command('lua r bridge') end, 1)
    return true
end

-- ---------------------------------------------------------------------------
-- v1.14.0: the other addons -- which are loaded (status file: addons = {name = version}) and
-- //bridge update all: loads the ones that are not, has each outdated one run its own update
-- (they check every file, keep the old ones and never go back a version), sees to
-- scripts/init.txt, and Bridge itself comes last because it reloads.
-- ---------------------------------------------------------------------------
U.all = {   -- from: the first version that can update itself
    {name = 'AutoAttack', dir = 'autoattack', repo = 'autoattack', branch = 'main', cmd = 'aa update me', from = '4.62'},   -- me: not the whole party
    {name = 'GearSwap', dir = 'GearSwap', repo = 'gearswap', branch = 'main', cmd = 'gs update', from = '1.0.14'},
    {name = 'FindAll', dir = 'findAll', repo = 'findall', branch = 'main', cmd = 'findall update', from = '2.0.0'},
    {name = 'GardenHelper', dir = 'GardenHelper', repo = 'gardenhelper', branch = 'major', cmd = 'gh update major', from = '2.32.0'},
    {name = 'MuleLogger', dir = 'MuleLogger', repo = 'mulelogger', branch = 'main', cmd = 'ml update', from = '2.65.0', mules = true},
}
-- whose PC: Shadowhammer's when he is among the bot's characters here; without a bot, when he has been on here
function U.which()
    local f, own = io.open(DIR .. 'bot_config.json', 'r'), nil
    if f then
        local l = f:read('*a'):match('"characters"%s*:%s*%[([^%]]*)%]'); f:close()
        if l and l:find('%a') then own = l:lower():find('"shadowhammer"', 1, true) ~= nil end
    end
    if own == nil then
        f = io.open(DIR .. 'status/Shadowhammer.json', 'r')
        own = f ~= nil
        if f then f:close() end
    end
    U.list = {}
    for _, a in ipairs(U.all) do if own or not a.mules then U.list[#U.list + 1] = a end end
end
U.list = {}
U.seen, U.t, U.lines = {}, 0, {}
-- "lua invoke <addon> dofile <file>" runs this inside the addon; one that is not loaded can't answer.
-- Bridge asks itself as well: without its own answer the way doesn't work here, and nobody is called missing.
U.probe_text = [[
-- Written by Bridge: run inside an addon, says that it is loaded and which version it is.
local a = type(_addon) == 'table' and _addon or {}
local m = ''
if type(aa_running) == 'function' and type(aa_get_mode) == 'function' then
    local ok, on = pcall(aa_running)
    local ok2, mode = pcall(aa_get_mode)
    m = ' ' .. (ok and on and ok2 and type(mode) == 'string' and mode:match('^%a+') or 'off')
end
windower.send_command('bridge here ' .. tostring(a.name):gsub('%s', '') .. ' ' .. tostring(a.version) .. m)
]]
function U.ask()
    local p = DIR .. 'probe.lua'
    if not U.written then
        local f = io.open(p, 'w')
        if not f then return end
        f:write(U.probe_text); f:close()
        U.written = true
    end
    p = p:gsub('\\', '/')
    windower.send_command('lua invoke "Bridge" dofile "' .. p .. '"')
    for _, a in ipairs(U.list) do windower.send_command('lua invoke "' .. a.dir .. '" dofile "' .. p .. '"') end
end
function U.here(name, v, mode)
    U.seen[(name or ''):lower()] = {v = v, at = os.clock(), mode = mode}
end
-- the second way: Windower's own list, which only goes to its console, so only with the console log on
function U.console()
    local p = windower.windower_path .. 'console.log'
    local f = io.open(p, 'rb')
    if not f then return false end
    local from = f:seek('end'); f:close()
    windower.send_command('lua memory')
    coroutine.sleep(3)
    f = io.open(p, 'rb')
    if not f then return false end
    f:seek('set', from)
    local s = f:read('*a') or ''; f:close()
    local any = false
    for l in s:gmatch('[^\r\n]+') do
        local n = l:match('^.->%s+(.-)%s+Memory:') or l:match('^%s*(.-)%s+Memory:')
        if n then U.here(n); any = true end
    end
    return any
end
function U.look()
    local t0 = os.clock()
    U.which()
    if U.way ~= 'console' then
        U.ask()
        coroutine.sleep(4)
        if U.seen.bridge and U.seen.bridge.at >= t0 then U.way = 'ask'; return true end
        if U.way == 'ask' then return true end   -- it did work: one slow answer
    end
    U.way = U.console() and 'console' or nil
    return U.way ~= nil
end
function U.tick(now)
    if now < U.t or U.busy and now - U.busy < 900 or U.looking and now - U.looking < 60 then return end
    U.t, U.looking = now + (U.way == 'console' and 120 or 30), now
    coroutine.schedule(function() U.look(); U.looking = nil end, 0)   -- never in a pcall: it sleeps
end
function U.disk(a)
    local f = io.open(windower.windower_path .. 'addons/' .. a.dir .. '/' .. (a.name == 'GearSwap' and 'gearswap' or a.dir) .. '.lua', 'rb')
    if not f then return nil end
    local s = f:read('*a'); f:close()
    return ('\n' .. s):match('\n_addon%.version%s*=%s*[\'"]([%d%.]+)[\'"]')
end
-- its version, or nil: not loaded (or not known, when U.way is nil)
function U.loaded(a, since)
    local e = U.seen[a.name:lower()]
    if not e or since and e.at < since or os.clock() - e.at > (U.way == 'console' and 270 or 75) then return nil end
    return e.v or U.disk(a) or '?'
end
function U.status()
    if not U.way then return nil end
    local l = {Bridge = _addon.version}
    for _, a in ipairs(U.list) do l[a.name] = U.loaded(a) end
    return l
end
-- what the addons say while they update; and whether GardenHelper / MuleLogger are at work
function U.heard(s)
    -- v1.17.1: AA's farm ended just now, whatever its farm file still says
    if s:find('[AA]', 1, true) and (s:match(' farm .- stopped %(') or s:find('fighting stopped', 1, true) or s:find('farm is not running', 1, true)) then
        U.stopped = os.time()
    end
    if s:match('^%W*GardenHelper') or s:match('^%W*MuleLogger') then
        table.insert(U.lines, os.clock())
        if #U.lines > 4 then table.remove(U.lines, 1) end
    end
    local l = s:lower()
    if U.now and not s:find('[Bridge]', 1, true) and l:find('update', 1, true) then
        for _, x in ipairs({'nothing changed', 'could not', 'cancelled', 'failed', 'refused', 'is busy', 'run is going', 'already up to date'}) do
            if l:find(x, 1, true) then U.err = s:gsub('^%s+', ''); return end
        end
    end
end
function U.github(repo, branch)
    local base = 'https://raw.githubusercontent.com/thrydwolfvalefor/' .. repo .. '/'
    local refs = http_get('https://github.com/thrydwolfvalefor/' .. repo .. '/info/refs?service=git-upload-pack')
    local sha = refs and refs:match('(' .. ('%x'):rep(40) .. ') refs/heads/' .. branch .. '%s')
    local m = http_get(base .. (sha or branch) .. '/manifest.txt')
    return m and ('\n' .. m):match('\nversion=([%d%.]+)')
end
-- until the addon answers (as version v); the game stands still while an addon downloads, so
-- this counts rounds and not seconds
function U.wait(a, v, rounds)
    local t0 = os.clock()
    for i = 1, rounds do
        if i % 2 == 1 and U.way == 'ask' then U.ask() end
        coroutine.sleep(2)
        if U.way == 'ask' then
            local h = U.loaded(a, t0)
            if h and (not v or h == v) then return true end
        elseif i >= 3 and (not v or U.disk(a) == v) then
            if v then coroutine.sleep(3) end
            U.here(a.name)
            return true
        end
        if v and U.err then return false end
    end
    return false
end
-- scripts/init.txt: a "lua load" line for each that has none; the file before it = init.txt.bak-addons
function U.init(names)
    local dir = windower.windower_path .. 'scripts/'
    local f = io.open(dir .. 'init.txt', 'rb')
    local s = f and f:read('*a') or ''
    if f then f:close() end
    local has, off = {}, {}
    local function scan(t)
        for line in t:gmatch('[^\r\n]+') do
            local l = line:lower():gsub('^%s+', '')
            local note = l:match('^//') or l:match('^#') or l:match('^%-%-')
            for part in l:gsub('^[/#%-%s]+', ''):gmatch('[^;]+') do
                local verb, n = part:match('^%s*lua%s+(%a+)%s+"?([^"%s]+)')
                if verb == 'l' or verb == 'load' then (note and off or has)[n] = true end
            end
        end
    end
    scan(s)
    local g = io.open(dir .. 'autoload/autoload.txt', 'rb')   -- the launcher's own list
    if g then scan(g:read('*a')); g:close() end
    local add, left = {}, {}
    for _, n in ipairs(names) do
        if not has[n:lower()] then
            if off[n:lower()] then left[#left + 1] = n else add[#add + 1] = n end
        end
    end
    if #add > 0 then
        local nl = (s:find('\r\n', 1, true) or not s:find('\n', 1, true)) and '\r\n' or '\n'
        if s ~= '' then
            local b = io.open(dir .. 'init.txt.bak-addons', 'wb')
            if not b then return nil, nil, 'init.txt could not be backed up, so it was left alone' end
            b:write(s); b:close()
        end
        local new = s .. ((s == '' or s:match('\n$')) and '' or nl)
        for _, n in ipairs(add) do new = new .. 'lua load ' .. n .. nl end
        local w = io.open(dir .. 'init.txt', 'wb')
        if not w then return nil, nil, 'init.txt could not be written' end
        w:write(new); w:close()
    end
    return add, left
end
function U.farm()
    if B.aa and B.aa.mode == 'farm' then return true end
    local p = windower.ffxi.get_player()
    local f = p and io.open(windower.windower_path .. 'addons/autoattack/data/remote/' .. p.name .. '_farm.txt', 'r')
    if not f then return false end
    local l = f:read('*l') or ''; f:close()
    local y, m, d, H_, M_, S_ = l:match('^(%d+)%-(%d+)%-(%d+) (%d+):(%d+):(%d+) running')
    local t = y and os.time({year = y, month = m, day = d, hour = H_, min = M_, sec = S_})
    if not t or U.stopped and t <= U.stopped then return false end
    return math.abs(os.time() - t) < 90
end
-- v1.21.0: what to call it in "aa farm ..."
function U.farm_name()
    local p = windower.ffxi.get_player()
    local f = p and io.open(windower.windower_path .. 'addons/autoattack/data/remote/' .. p.name .. '_farm.txt', 'r')
    local s = f and f:read('*a') or ''
    if f then f:close() end
    if s:match('^[^\n]- running beads') then return 'beads' end
    local n, rest = s:match('farm loop (.-) %-%- (.-)\n')
    if n and s:match('^[^\n]- running') then
        local want = rest:match(': have %d+ of (%d+)%.')
        return n .. (want and ' ' .. want or '')
    end
    return B.aa and B.aa.mode == 'farm' and B.aa.what or nil
end
function U.step(s) U.beat = os.clock(); say('addons: ' .. s); out('addons: ' .. s) end
-- v1.17.1: "now" = he was asked and said yes. A fight gets 20 s to end by itself (AA still fights
-- then); after that it goes ahead unless his HP is under 50%, for up to 2 min.
function U.clear_now()
    if Z.fighting() then
        U.step('giving this fight a moment')
        local t0 = os.clock()
        while Z.fighting() do
            local p = windower.ffxi.get_player()
            local hpp = p and p.vitals and p.vitals.hpp or 0
            local t = os.clock() - t0
            if t >= 20 and hpp >= 50 then break end
            if t >= 120 then return 'he is in a fight with ' .. hpp .. '% HP, so nothing was changed; press it again when he is safe' end
            coroutine.sleep(0.3)
        end
    end
    if U.farm() then
        if not R.next then local f = U.farm_name(); if f then R.set(f, true) end end   -- it goes on afterwards
        U.step('stopping the farm')
        windower.send_command('aa farm stop')
        coroutine.sleep(3)
    end
end
function U.go(now)
    local done = {}
    local function note(s) done[#done + 1] = s; U.step(s) end
    if now then
        local why = U.clear_now()
        if why then return why end
    elseif Z.fighting() then
        U.step('after this fight')
        local t0 = os.clock()
        while Z.fighting() and os.clock() - t0 < 120 do coroutine.sleep(0.3) end
        if Z.fighting() then return 'still fighting; try again after it' end
    end
    U.step('looking which are loaded')
    local t0 = os.clock()
    local known = U.look()
    -- v1.21.0: aa fight / pull / assist goes on afterwards. AA carries on by itself when it updates
    -- itself; R looks, and only says it again when it didn't.
    local e_ = U.seen.autoattack
    local mode = B.aa and (B.aa.mode == 'fight' or B.aa.mode == 'pull' or B.aa.mode == 'assist') and B.aa.mode
        or e_ and (e_.mode == 'pull' or e_.mode == 'assist') and e_.mode
    if mode and not R.next then R.set('=' .. mode, true) end
    local names = {'Bridge'}
    for _, a in ipairs(U.list) do
        local have = U.disk(a)
        if not have then note(a.name .. ' is not installed')
        else
            names[#names + 1] = a.dir
            U.now, U.err = a, nil
            local v, ok = known and U.loaded(a, t0) or nil, true
            local what = 'v' .. have
            if not v then
                windower.send_command('lua load ' .. a.dir)
                ok = U.wait(a, nil, 12)
                what = what .. (known and ' loaded' or '')
            elseif v ~= have and v ~= '?' then   -- newer files than the ones it runs
                windower.send_command(a.name == 'AutoAttack' and 'aa reload' or 'lua r ' .. a.dir)   -- aa reload: it remembers the fight
                ok = U.wait(a, have, 12)
                if not ok and a.name == 'AutoAttack' then   -- it doesn't even do that any more
                    windower.send_command('lua r autoattack')
                    ok = U.wait(a, have, 15)
                end
                what = what .. ' reloaded'
            end
            if not ok then note(a.name .. ' did not load')
            else
                local new = U.github(a.repo, a.branch)
                if not new then note(a.name .. ' ' .. what .. '; GitHub could not be read')
                elseif vcmp(have, new) >= 0 then note(a.name .. ' ' .. what .. (what == 'v' .. have and ' is up to date' or ''))
                elseif vcmp(have, a.from) < 0 then note(a.name .. ' v' .. have .. ' is too old to update itself: put v' .. new .. ' in its folder by hand once')
                else
                    U.step(a.name .. ' v' .. have .. ' -> v' .. new .. '...')
                    U.err = nil
                    windower.send_command(a.cmd)
                    local got = U.wait(a, new, 45)
                    if not got and now and U.err and U.err:find('is busy', 1, true) then   -- v1.17.1: AA in the middle of an invite or the like
                        U.err = nil
                        windower.send_command('aa cancel')
                        coroutine.sleep(2)
                        windower.send_command(a.cmd)
                        got = U.wait(a, new, 45)
                    end
                    if got then note(a.name .. ' updated: v' .. have .. ' -> v' .. new)
                    elseif U.err and U.err:lower():find('already up to date', 1, true) then note(a.name .. ' v' .. have .. ': GitHub still hands out the old files, try again in 5 minutes')
                    else note(a.name .. ' is still v' .. have .. ': ' .. (U.err or 'it gave no answer')) end
                end
            end
        end
    end
    local add, left, e = U.init(names)
    if e then note(e)
    elseif #add > 0 then note('init.txt: added ' .. table.concat(add, ', ')) end
    if left and #left > 0 then note('init.txt: left alone, switched off there: ' .. table.concat(left, ', ')) end
    local new = U.github('bridge', 'main')
    if not new then note('Bridge v' .. _addon.version .. '; GitHub could not be read')
    elseif vcmp(_addon.version, new) >= 0 then note('Bridge v' .. _addon.version .. ' is up to date')
    elseif B.update() then note('Bridge updated: v' .. _addon.version .. ' -> v' .. new)
    else note('Bridge is still v' .. _addon.version .. ': the update did not work') end
    out('addons done: ' .. table.concat(done, ' | '))
end
function U.run(now)
    -- already at it: v1.17.1: "now" gets past one that hasn't said a word for 3 min
    local at_it = U.busy and os.clock() - U.busy < 900 and not (now and os.clock() - (U.beat or U.busy) > 180)
    local why = not me_name() and 'nobody is logged in' or (at_it and 'already at it') or (Z.step and 'the shutdown is on its way')
        or (B.shooting and 'a portrait is being taken') or (not now and U.farm() and 'a farm is running, stop it first')
        or (not now and #U.lines >= 4 and os.clock() - U.lines[1] < 60 and 'GardenHelper or MuleLogger is at work, try again when they are done')
    if why and why ~= 'already at it' and R.next and not R.next.restart then R.clear() end   -- the farm wasn't stopped
    if why then say('addons: not now (' .. why .. ')'); out('addons done: not now, ' .. why); return end
    U.busy = os.clock()   -- a time, so an error can't block it for good
    coroutine.schedule(function()
        local e = U.go(now)
        U.busy, U.now, U.t = nil, nil, 0
        if e then
            if R.next and not R.next.restart then R.clear() end
            say('addons: ' .. e); out('addons done: ' .. e)
        end
    end, 0)
end

-- ---------------------------------------------------------------------------
-- v1.20.0: //bridge farm <farm> -- aa stop, then the farm, again if AA says nothing (v1.20.1: AA is only
-- reloaded when it doesn't answer or has a newer file; then this waits until it is there). "after <farm>": once the update under way is done, no
-- stop. One at a time: pressed again it changes nothing. Kept in a file, so that it goes on when
-- Bridge itself is reloaded.
-- ---------------------------------------------------------------------------
R.file = DIR .. 'farm_next.txt'
function R.say(s)
    local heard = os.clock() <= B.echo   -- then the chat line gets into the out file by itself
    say('farm: ' .. s)
    if not heard then out('farm: ' .. s) end
end
function R.what(f) return f:sub(1, 1) == '=' and 'aa ' .. f:sub(2) or f end   -- "=fight": not a farm
function R.clear()
    if R.next then R.next = nil; os.remove(R.file) end
end
function R.set(farm, after)
    local n = me_name()
    if not n or farm == '' then return end
    if Z.step then return R.say('not now, the shutdown is on its way.') end
    if R.next and R.next.farm == farm and os.time() - R.next.at < 300 then return R.say(farm .. ' is being started already, one moment.') end
    R.gen = (R.gen or 0) + 1
    R.on = nil
    R.next = {who = n, farm = farm, restart = not after, at = os.time(), t = os.clock() + (after and 5 or 0)}
    local f = io.open(R.file, 'w')
    if f then f:write(table.concat({n, farm, after and 0 or 1, os.time()}, '|') .. '\n'); f:close() end
    if after then R.say(R.what(farm) .. ' starts again after the update.') end
end
function R.load()   -- what was on its way when Bridge was reloaded
    local f = io.open(R.file, 'r')
    if not f then return end
    local n, farm, rl, at = (f:read('*l') or ''):match('^([^|]+)|([^|]+)|(%d)|(%d+)$'); f:close()
    if n and os.time() - tonumber(at) < 900 then R.next = {who = n, farm = farm, restart = rl == '1', at = tonumber(at), t = os.clock() + 5}
    else os.remove(R.file) end
end
function R.go(j, gen)
    local aa
    for _, a in ipairs(U.all) do if a.name == 'AutoAttack' then aa = a end end
    local function mine() return R.next == j and R.gen == gen and me_name() == j.who end
    if not U.way then U.look() end
    if j.farm:sub(1, 1) == '=' then   -- aa fight, pull, assist
        if not U.wait(aa, nil, 15) or not mine() then return end
        coroutine.sleep(8)   -- AA's own "carrying on"
        if not mine() then return end
        U.wait(aa, nil, 5)
        local e = U.seen.autoattack
        if e and (e.mode == 'pull' or e.mode == 'assist') then return 'AutoAttack carries on.' end
        if not mine() then return end
        windower.send_command(R.what(j.farm))
        return R.what(j.farm) .. ' again.'
    end
    local function start(tries)   -- the farm command until AA says something about a farm
        for n = 1, tries do
            if not mine() then return end
            R.ack, R.listen = nil, true
            windower.send_command('aa farm ' .. j.farm)
            for _ = 1, 24 do
                coroutine.sleep(0.5)
                if R.ack or not mine() then break end
            end
            R.listen = nil
            if R.ack == 'on' and j.restart and n < tries then   -- the old one still runs
                windower.send_command('aa stop')
                coroutine.sleep(3)
            elseif R.ack then return true end
        end
    end
    -- AA is there: aa stop is all it takes. A reload only when it doesn't answer, or its file is newer.
    local up = U.wait(aa, nil, 5)
    if not mine() then return end
    if up and (U.way ~= 'ask' or U.loaded(aa) == U.disk(aa)) then
        if j.restart then
            R.say('stopping AutoAttack, then ' .. j.farm .. '.')
            windower.send_command('aa stop')
            coroutine.sleep(3)
        end
        if start(2) then return j.farm .. ' is on its way.' end
        if not mine() then return end
    end
    R.say((up and 'AutoAttack needs a reload' or 'AutoAttack does not answer, reloading it') .. ', then ' .. j.farm .. '.')
    windower.send_command('lua r autoattack')
    coroutine.sleep(2)   -- an answer of the old one may still come in
    up = U.wait(aa, nil, 15)
    if not mine() then return end
    if not up then
        windower.send_command('lua load autoattack')
        up = U.wait(aa, nil, 15)
        if not mine() then return end
    end
    if not up then return 'AutoAttack does not answer, so ' .. j.farm .. ' was not started.' end
    coroutine.sleep(U.way and 2 or 6)
    if start(3) then return j.farm .. ' is on its way.' end
    return mine() and 'AutoAttack said nothing to "aa farm ' .. j.farm .. '".' or nil
end
function R.tick(now)
    local j = R.next
    if not j or now < j.t or R.on and now - R.on < 240 or U.busy and now - U.busy < 900 or Z.step or B.shooting then return end
    if me_name() ~= j.who then return end
    R.on, R.gen = now, (R.gen or 0) + 1
    local gen = R.gen
    coroutine.schedule(function()
        local s = R.go(j, gen)
        if R.gen ~= gen then return end   -- another one took over
        R.on = nil
        if s then R.say(s) end
        if R.next == j then R.clear() end
    end, 0)
end
function R.heard(s)
    if not R.listen or not s:find('[AA]', 1, true) then return end
    local l = s:lower()
    if (l:find('farm', 1, true) or l:find('plan for', 1, true)) and not l:find('stopped', 1, true) then
        R.ack = (l:find('already running', 1, true) or l:find('farm tomb is running', 1, true)) and 'on' or 'new'
    end
end
R.load()

-- ---------------------------------------------------------------------------
-- v1.21.0: the bags for the gear review (data/bags_<name>.json, once a minute when something changed)
-- and //bridge gear move <id,id,...>: those pieces into a wardrobe with room, by way of the inventory
-- ---------------------------------------------------------------------------
M.bags = {{0, 'inventory'}, {8, 'wardrobe'}, {10, 'wardrobe2'}, {11, 'wardrobe3'}, {12, 'wardrobe4'}, {13, 'wardrobe5'},
    {14, 'wardrobe6'}, {15, 'wardrobe7'}, {16, 'wardrobe8'}, {5, 'satchel'}, {6, 'sack'}, {7, 'case'},
    {1, 'safe'}, {9, 'safe2'}, {2, 'storage'}, {4, 'locker'}}
M.house = {[1] = true, [9] = true, [2] = true, [4] = true}   -- only in the Mog House
M.t = 0
function M.write(now)
    local p, all = windower.ffxi.get_player(), windower.ffxi.get_items()
    if not (p and type(all) == 'table' and type(all.inventory) == 'table' and (all.inventory.max or 0) > 0) then return end
    local o = {name = p.name, jobs = p.jobs, bags = {}}
    for _, b in ipairs(M.bags) do
        local t = all[b[2]]
        if type(t) == 'table' and (t.max or 0) > 0 then
            o.bags[b[2]] = {id = b[1], max = t.max, count = t.count or 0, off = t.enabled == false or nil, items = id_list_all(t)}
        end
    end
    local s = json(o)
    if s == M.last and not now then return end
    M.last, o.at = s, os.time()
    local f = io.open(DIR .. 'bags_' .. p.name .. '.json', 'w')
    if f then f:write(json(o) .. '\n'); f:close() end
end
function M.tick(now)
    if now < M.t or M.busy then return end
    M.t = now + 60
    M.write()
end
function M.find(bag, id)   -- a free one (not worn, not in the bazaar)
    local t = windower.ffxi.get_items(bag)
    if type(t) ~= 'table' or t.enabled == false then return nil end
    for i = 1, t.max or 80 do
        local it = t[i]
        if type(it) == 'table' and it.id == id and (it.status or 0) == 0 then return i, it.count or 1 end
    end
end
function M.gone(bag, i, id)   -- until that slot has changed
    for _ = 1, 20 do
        coroutine.sleep(0.25)
        local it = windower.ffxi.get_items(bag, i)
        if not it or it.id ~= id then return true end
    end
    return false
end
function M.room()
    for _, b in ipairs(M.bags) do
        if b[2]:find('^wardrobe') then
            local t = windower.ffxi.get_items(b[1])
            if type(t) == 'table' and t.enabled ~= false and (t.max or 0) > (t.count or 0) then return b[1], b[2] end
        end
    end
end
function M.one(id)
    for _, b in ipairs(M.bags) do
        if b[2]:find('^wardrobe') and M.find(b[1], id) then return 'is in a wardrobe already' end
    end
    local bag, name = M.room()
    if not bag then return 'no wardrobe has room' end
    local i, n = M.find(0, id)
    if not i then
        local info, locked = windower.ffxi.get_info() or {}, false
        for _, b in ipairs(M.bags) do
            if b[1] ~= 0 and not b[2]:find('^wardrobe') then
                local k = M.find(b[1], id)
                if k and M.house[b[1]] and not info.mog_house then locked = true
                elseif k then
                    local inv = windower.ffxi.get_items(0)
                    if (inv.count or 0) >= (inv.max or 0) then return 'the inventory is full' end
                    windower.ffxi.get_item(b[1], k, 1)
                    if not M.gone(b[1], k, id) then return 'did not come out of the ' .. b[2] end
                    for _ = 1, 12 do
                        i, n = M.find(0, id)
                        if i then break end
                        coroutine.sleep(0.25)
                    end
                    if not i then return 'did not arrive in the inventory' end
                    break
                end
            end
        end
        if not i then return locked and 'only in the Mog House' or 'not found, or you wear it' end
    end
    windower.ffxi.put_item(bag, i, n)
    if not M.gone(0, i, id) then return 'did not go into ' .. name end
    return 'moved to ' .. name, true
end
function M.move(list)
    local ids = {}
    for x in tostring(list or ''):gmatch('%d+') do ids[#ids + 1] = tonumber(x) end
    if #ids == 0 then return end
    if M.busy and os.clock() - M.busy < 300 then return out('gear done: busy') end
    M.busy = os.clock()
    coroutine.schedule(function()
        local t0 = os.clock()
        while Z.fighting() and os.clock() - t0 < 60 do coroutine.sleep(0.5) end
        local moved, res_ = 0, {}
        for _, id in ipairs(ids) do
            local p = windower.ffxi.get_player()
            if not p then break end
            local r, ok
            if Z.fighting() then r = 'you are in a fight'
            elseif p.status ~= 0 then r = 'you are busy'
            else r, ok = M.one(id) end
            if ok then moved = moved + 1; coroutine.sleep(0.5) end
            res_[#res_ + 1] = id .. '=' .. r
        end
        M.busy = nil
        M.write(true)
        say('gear: ' .. moved .. ' of ' .. #ids .. ' piece(s) moved to a wardrobe.')
        out('gear done: ' .. table.concat(res_, '|'))
    end, 0)
end

-- ---------------------------------------------------------------------------
-- v1.13.0: //bridge shutdown -- everything happens here, so it goes on without Discord
-- ---------------------------------------------------------------------------
Z.garden = 280
Z.town = {}   -- where the game may be closed at once when the garden can't be reached
for _, z in ipairs({26, 48, 50, 53, 70, 71, 80, 87, 94, 230, 231, 232, 233, 234, 235, 236, 237, 238, 239, 240, 241, 242,
    243, 244, 245, 246, 247, 248, 249, 250, 252, 256, 257, 280, 281, 284, 285}) do Z.town[z] = true end
function Z.say(s) say('shutdown: ' .. s); out('shutdown: ' .. s) end
function Z.set(step) Z.step = step; if step then Z.say(step) end; pcall(write_status) end
function Z.zone() local i = windower.ffxi.get_info(); return i and i.logged_in ~= false and i.zone or 0 end
function Z.safe() local i = windower.ffxi.get_info(); return i and (i.mog_house or Z.town[i.zone]) and true or false end
-- waits; false = cancelled, or another character
function Z.sleep(gen, s)
    local e = os.clock() + s
    repeat coroutine.sleep(math.min(0.5, s)) until os.clock() >= e or Z.gen ~= gen
    local n = me_name()
    return Z.gen == gen and (n == nil or n == Z.who)
end
-- engaged, or something close has you as its target's owner and still lives
function Z.fighting()
    local p = windower.ffxi.get_player()
    if not p then return false end
    if p.status == 1 then return true end
    for _, m in pairs(windower.ffxi.get_mob_array() or {}) do
        if m and m.is_npc and m.claim_id == p.id and m.status == 1 and (m.hpp or 0) > 0 and (m.distance or 1e9) < 625 then return true end
    end
    return false
end
-- v1.13.3: he can act: loaded, no scene or menu talk (status 4)
function Z.ready()
    local p, m = windower.ffxi.get_player(), windower.ffxi.get_mob_by_target('me')
    return p and m and m.x and Z.zone() ~= 0 and p.status ~= 4 and true or false
end
function Z.go(gen)
    local function sleep(s) return Z.sleep(gen, s) end
    -- 1. the fight at hand; the moment it is over AA is told to stop, before it finds the next one
    if Z.fighting() then
        Z.set('finishing the fight')
        local t0 = os.clock()
        while Z.fighting() and os.clock() - t0 < 180 do if not sleep(0.3) then return end end
    end
    windower.send_command('aa stop')
    if not sleep(0.5) then return end
    windower.send_command('ml stop')
    windower.send_command('gh stop')
    if not sleep(3) then return end
    local p = windower.ffxi.get_player()
    if p and (p.status == 2 or p.status == 3) then return 'the character is dead' end
    -- 2. out of the field
    if not Z.safe() then
        Z.set('warping out')
        for try = 1, 3 do
            if try > 1 then   -- AA may not be loaded
                windower.send_command('lua load autoattack')
                if not sleep(8) then return end
            end
            local z0, t0 = Z.zone(), os.clock()
            windower.send_command('aa warp')
            while os.clock() - t0 < 45 and (Z.zone() == z0 or not me_name()) do if not sleep(1) then return end end
            if Z.zone() ~= z0 then break end
        end
        if not sleep(8) then return end   -- the new zone loads
    end
    -- 3. the garden; when he stands still for 45 s it is asked for again
    if Z.zone() ~= Z.garden then
        Z.set('going to the Mog Garden')
        local t0, still, sent, lx, ly, lz = os.clock(), 0, 0, nil, nil, nil
        while Z.zone() ~= Z.garden and os.clock() - t0 < 420 do
            local m, z = windower.ffxi.get_mob_by_target('me'), Z.zone()
            if sent == 0 or os.clock() - still >= 45 then
                if sent >= 4 then break end
                if sent > 0 then
                    windower.send_command('lua load autoattack')
                    if not sleep(6) then return end
                end
                windower.send_command('aa nav #z280')
                sent, still = sent + 1, os.clock()
            elseif not m or z ~= lz or not lx or math.abs(m.x - lx) + math.abs(m.y - ly) > 0.5 then
                still = os.clock()
            end
            if m then lx, ly = m.x, m.y end
            lz = z
            if not sleep(1) then return end
        end
        if Z.zone() ~= Z.garden then
            if not Z.safe() then return 'it got no further than ' .. ((res.zones[Z.zone()] or {}).en or 'the way home') end
            Z.say('the Mog Garden could not be reached, but this is a town')
            windower.send_command('aa stop')
        end
        if not sleep(12) then return end   -- everything loads
    end
    -- 4. good night
    -- v1.13.3: only once he could act for 3 s in a row (90 s at most: then it is tried anyway)
    local t0, ok_t = os.clock(), nil
    while os.clock() - t0 < 90 do
        if not Z.ready() then
            if Z.step ~= 'waiting for everything to load' then Z.set('waiting for everything to load') end
            ok_t = nil
        else
            ok_t = ok_t or os.clock()
            if os.clock() - ok_t >= 3 then break end
        end
        if not sleep(0.5) then return end
    end
    Z.set('closing the game')
    -- /shutdown is a toggle: sent again only when the game refused it, or a minute later
    local sent, no = 0, 0
    while sent < 3 and no < 20 do
        Z.no, Z.sent = nil, os.clock()
        windower.send_command('input /shutdown')
        if not sleep(5) then return end
        if Z.no then
            no = no + 1
            if no == 1 then Z.say('the game is not ready for it yet, trying again every few seconds') end
            if Z.no == 'window' then windower.send_command('setkey escape down; wait 0.1; setkey escape up') end
            local t1 = os.clock()
            repeat if not sleep(1) then return end until Z.ready() or os.clock() - t1 > 30
        else
            sent = sent + 1
            if not sleep(55) then return end   -- half a minute where the game counts down
        end
    end
    return 'the game did not close'
end
function B.shutdown(cancel)
    if cancel then
        if not Z.step then return Z.say('nothing to cancel.') end
        Z.gen = Z.gen + 1
        windower.send_command('aa stop')
        if Z.step == 'closing the game' then windower.send_command('input /shutdown off') end   -- the countdown
        Z.say('cancelled.')
        return Z.set(nil)
    end
    if Z.step then return Z.say('on its way already (' .. Z.step .. ').') end
    if B.shooting then return Z.say('a portrait is being taken, try again in a moment.') end
    local p = windower.ffxi.get_player()
    if not p then return end
    Z.gen, Z.failed, Z.who = Z.gen + 1, nil, p.name
    local gen = Z.gen
    Z.set('getting ready')
    coroutine.schedule(function()
        local why = Z.go(gen)
        if Z.gen ~= gen then return end   -- cancelled
        Z.failed = why
        if why then Z.say('given up -- ' .. why .. '.') end
        Z.set(nil)
    end, 0)
end

windower.register_event('addon command', function(cmd, a1, a2, ...)   -- not "arg": Lua 5.1 hides that name in a function with ...
    cmd = (cmd or ''):lower()
    if cmd == 'farm' then
        if not a1 then return R.say('which one? //bridge farm Glavoid Shell') end
        local w = {a1, a2, ...}
        local after = (a1 or ''):lower() == 'after' and #w > 1
        if after then table.remove(w, 1) end
        return R.set(table.concat(w, ' '), after)
    end
    if cmd == 'gear' then
        if (a1 or ''):lower() == 'move' then M.move(a2) end
        return
    end
    if cmd == 'vorseals' then   -- read them now, if they are in reach
        VR.done, VR.tries, VR.next, VR.loud = {}, 0, 0, true
        VR.tell(me_name() or '')
        return
    end
    if cmd == 'here' then U.here(a1, a2, ...)   -- an addon's answer to U.ask
    elseif cmd == 'update' and (a1 or ''):lower() == 'all' then U.run((a2 or ''):lower() == 'now')
    elseif cmd == 'update' then
        B.update((a1 or ''):lower() == 'check')
    elseif cmd == 'portrait' then
        B.portrait((a1 or ''):lower() == 'files', (a1 or ''):lower() == 'fast')
    elseif cmd == 'shutdown' then
        B.shutdown((a1 or ''):lower() == 'cancel')
    elseif cmd == 'status' then
        write_status()
        windower.add_to_chat(207, '[Bridge] status written: ' .. DIR .. 'status/' .. tostring(me_name()) .. '.json')
    else
        windower.add_to_chat(207, '[Bridge] v' .. _addon.version .. ' -- inbox: ' .. DIR .. 'inbox/<name>.txt, results: ' .. DIR .. 'out/<name>.txt, status: ' .. DIR .. 'status/<name>.json')
    end
end)
