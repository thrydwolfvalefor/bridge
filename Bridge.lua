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

v1.1.0 (Mark, 12-29: "ensure that bridge has an //bridge update, command to get the latest
update from github")
v1.2.0 (Mark, 12-29: the Discord bot): bridge_bot.py + start_bot.bat ship with Bridge; a line
with a ; in it is refused (Windower runs what follows it as a second command, which the allow
list never saw).
]]
_addon.name = 'Bridge'
_addon.author = 'Shadowhammer'
_addon.version = '1.2.0'
_addon.commands = {'bridge'}

local res = require('resources')

local B = {t_in = 0, t_st = 0, echo = 0}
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
    '^wait%s+%d+%.?%d*$', '^bridge update$', '^bridge update check$', '^bridge status$',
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
                B.echo = os.clock() + 20
                windower.send_command(l)
                if self_reload then return end
                coroutine.sleep(1)
            end
        end
        B.busy = nil
    end, 0)
end

-- what the addons say after a command
windower.register_event('incoming text', function(text)
    if os.clock() > B.echo then return end
    local s = tostring(text or ''):gsub('[%z\1-\31\127]', '')
    if s:find('[AA]', 1, true) or s:find('GardenHelper', 1, true) or s:find('MuleLogger', 1, true)
       or s:find('GearSwap', 1, true) or s:find('Bridge', 1, true) then out('  ' .. s) end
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

local function build_status()
    local p = windower.ffxi.get_player()
    if not p then return nil end
    local info = windower.ffxi.get_info() or {}
    local me = windower.ffxi.get_mob_by_target('me')
    local t = windower.ffxi.get_mob_by_target('t')
    local items = windower.ffxi.get_items() or {}
    local z = info.zone and res.zones[info.zone]
    local S = {
        updated = os.time(),
        updated_text = os.date('%Y-%m-%d %H:%M:%S'),
        name = p.name,
        job = string.format('%s%s/%s%s', tostring(p.main_job or '?'), tostring(p.main_job_level or ''), tostring(p.sub_job or '-'), tostring(p.sub_job_level or '')),
        hp = p.vitals and p.vitals.hp, max_hp = p.vitals and p.vitals.max_hp, hpp = p.vitals and p.vitals.hpp,
        mp = p.vitals and p.vitals.mp, max_mp = p.vitals and p.vitals.max_mp, mpp = p.vitals and p.vitals.mpp,
        tp = p.vitals and p.vitals.tp,
        status = STATUS_TXT[p.status] or tostring(p.status),
        zone = z and z.en or tostring(info.zone), zone_id = info.zone,
        pos = me and me.x and {x = math.floor(me.x * 10 + 0.5) / 10, y = math.floor(me.y * 10 + 0.5) / 10, z = math.floor((me.z or 0) * 10 + 0.5) / 10} or nil,
        target = t and {name = t.name, hpp = t.hpp, distance = t.distance and math.floor(math.sqrt(t.distance) * 10 + 0.5) / 10, claimed = (t.claim_id or 0) ~= 0} or nil,
        gil = items.gil,
        inventory = items.inventory and string.format('%d/%d', (items.inventory.count or 0), (items.inventory.max or 0)) or nil,
        prism_powder = count_item(items, 4164), silent_oil = count_item(items, 4165),
    }
    local buffs = {}
    for _, b in ipairs(p.buffs or {}) do local r = res.buffs[b]; if r and b ~= 255 then buffs[#buffs + 1] = r.en end end
    S.buffs = buffs
    local party = {}
    local pt = windower.ffxi.get_party() or {}
    for _, k in ipairs({'p1', 'p2', 'p3', 'p4', 'p5'}) do
        local m = pt[k]
        if type(m) == 'table' and m.name then party[#party + 1] = {name = m.name, hpp = m.hpp, mpp = m.mpp, tp = m.tp} end
    end
    S.party = party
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

windower.register_event('load', function() mkdirs(); B.ready = os.clock() + 5 end)

windower.register_event('prerender', function()
    local now = os.clock()
    if not B.ready or now < B.ready then return end
    if now >= B.t_st then B.t_st = now + 5; write_status() end
    if not B.busy and now >= B.t_in then
        B.t_in = now + 2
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
end

windower.register_event('addon command', function(cmd, arg)
    cmd = (cmd or ''):lower()
    if cmd == 'update' then
        B.update((arg or ''):lower() == 'check')
    elseif cmd == 'status' then
        write_status()
        windower.add_to_chat(207, '[Bridge] status written: ' .. DIR .. 'status/' .. tostring(me_name()) .. '.json')
    else
        windower.add_to_chat(207, '[Bridge] v' .. _addon.version .. ' -- inbox: ' .. DIR .. 'inbox/<name>.txt, results: ' .. DIR .. 'out/<name>.txt, status: ' .. DIR .. 'status/<name>.json')
    end
end)
