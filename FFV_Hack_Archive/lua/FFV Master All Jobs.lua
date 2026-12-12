-- FFV Advance (USA) - instantly master every job (testing helper) for mGBA 0.10+
-- Load via Tools > Scripting... > File > Load script.
-- It masters all 24 real jobs for the 4 party slots right away, and again any time
-- you press L + R + Select. After it runs, change job or open the menu so the game
-- recalculates stats.
--
-- How it works (from the ROM's own code):
--   gs   = [0x02000FD4]
--   base = [gs + 0x4360]                      -- character array (0x64 bytes per slot)
--   job level word for slot s, job k = 16-bit at base + 0x4C4 + s*0x34 + k*2
--   top nibble = job level, low 12 bits = progress; mastered when level >= REQ[k]
--   REQ table lives in ROM at 0x0814B1FC (one byte per job)

local GS_PTR     = 0x02000FD4
local CHAR_ARRAY = 0x4360
local LEVEL_OFS  = 0x4C4
local SLOT_STEP  = 0x34
local REQ_TABLE  = 0x0814B1FC
local NUM_JOBS   = 24      -- jobs 0..23; Freelancer (24) and Mime (25) are not masterable
local NUM_SLOTS  = 4

local applied = false

local function masterAll()
  local gs = emu:read32(GS_PTR)
  if gs < 0x02000000 or gs >= 0x03008000 then return false end
  local base = emu:read32(gs + CHAR_ARRAY)
  if base < 0x02000000 or base >= 0x03008000 then return false end

  for slot = 0, NUM_SLOTS - 1 do
    for k = 0, NUM_JOBS - 1 do
      local addr = base + LEVEL_OFS + slot * SLOT_STEP + k * 2
      local req  = emu:read8(REQ_TABLE + k)
      local cur  = emu:read16(addr)
      if (cur >> 12) < req then
        emu:write16(addr, (req << 12) | (cur & 0x0FFF))
      end
    end
  end
  console:log(string.format("All jobs mastered for %d party slots (char array at 0x%08X).", NUM_SLOTS, base))
  return true
end

local held = false
callbacks:add("frame", function()
  -- first run: keep trying until the game has initialised its save data
  if not applied and emu:currentFrame() % 30 == 0 then
    applied = masterAll()
  end
  -- hotkey: L + R + Select
  local keys = emu:getKeys()
  local combo = (1 << C.GBA_KEY.L) | (1 << C.GBA_KEY.R) | (1 << C.GBA_KEY.SELECT)
  local down = (keys & combo) == combo
  if down and not held then masterAll() end
  held = down
end)

console:log("FFV mastery script loaded. Press L+R+Select to re-apply.")
