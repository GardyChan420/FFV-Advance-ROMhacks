-- FFV Advance (USA) - MEME MODE: Lv255 + every job mastered + 9999 HP/MP  (testing helper)
-- For mGBA 0.10+.  Tools > Scripting... > File > Load script.
--
--   * Applies automatically as soon as a real party is loaded (title screen is ignored).
--   * L + R + Select  : apply again (e.g. after a new battle or a party change).
--   * L + R + Start   : toggle STAT LOCK (STR/AGI/STA/MAG forced to STAT_VALUE, re-applied every 15 frames).
--
-- After it runs, change job or open the job menu once so the game recalculates stat bonuses
-- from the newly mastered jobs (the hack only recomputes stats on job change / level-up).
-- Level, exp, HP and MP are written directly, so they take effect at once (a battle copies them at its start).
--
-- Layout (from the ROM's own code and RAM dumps of a save):
--   gs   = [0x02000FD4]            game state pointer
--   base = [gs + 0x4360]           character array, 0x64 bytes per slot
--   slot +0x01 job id, +0x02 level, +0x04 exp (u32), +0x08/+0x0A HP now/max, +0x0C/+0x0E MP now/max (u16)
--   slot +0x2E..0x31 base STR/AGI/STA/MAG, +0x32..0x35 effective STR/AGI/STA/MAG
--   job level word for slot s, job k = u16 at base + 0x4C4 + s*0x34 + k*2 (top nibble = job level)
--   mastery requirement per job: byte at ROM 0x0814B1FC + k

local CFG = {
  LEVEL       = 255,
  EXP         = 9934723,
  MAX_HP      = 9999,
  MAX_MP      = 9999,
  MASTER_JOBS = true,
  STAT_VALUE  = 255,      -- used only while STAT LOCK is on
  AUTO_APPLY  = true,
}

local GS_PTR     = 0x02000FD4
local CHAR_ARRAY = 0x4360
local CHAR_STEP  = 0x64
local LEVEL_OFS  = 0x4C4
local SLOT_STEP  = 0x34
local REQ_TABLE  = 0x0814B1FC
local NUM_JOBS   = 24      -- jobs 0..23; Freelancer (24) and Mime (25) are not masterable
local NUM_SLOTS  = 4

local function inRam(p)
  return (p >= 0x02000000 and p < 0x02040000) or (p >= 0x03000000 and p < 0x03008000)
end

local function charBase()
  local gs = emu:read32(GS_PTR)
  if not inRam(gs) then return nil end
  local base = emu:read32(gs + CHAR_ARRAY)
  if not inRam(base) then return nil end
  return base
end

-- a slot holds a real character when its job/level/HP fields are plausible
local function looksReal(p)
  local job, lv, maxhp = emu:read8(p + 1), emu:read8(p + 2), emu:read16(p + 0x0A)
  return job <= 25 and lv >= 1 and lv <= 255 and maxhp > 0
end

local function applyAll()
  local base = charBase()
  if not base or not looksReal(base) then return false end

  local done = 0
  for slot = 0, NUM_SLOTS - 1 do
    local p = base + slot * CHAR_STEP
    if looksReal(p) then
      emu:write8(p + 2, CFG.LEVEL)
      emu:write32(p + 4, CFG.EXP)
      emu:write16(p + 0x08, CFG.MAX_HP)
      emu:write16(p + 0x0A, CFG.MAX_HP)
      emu:write16(p + 0x0C, CFG.MAX_MP)
      emu:write16(p + 0x0E, CFG.MAX_MP)
      if CFG.MASTER_JOBS then
        for k = 0, NUM_JOBS - 1 do
          local addr = base + LEVEL_OFS + slot * SLOT_STEP + k * 2
          local req  = emu:read8(REQ_TABLE + k)
          local cur  = emu:read16(addr)
          if (cur >> 12) < req then
            emu:write16(addr, (req << 12) | (cur & 0x0FFF))
          end
        end
      end
      done = done + 1
    end
  end
  console:log(string.format("MEME MODE: %d characters -> Lv%d, %s, HP/MP %d/%d (char array 0x%08X).",
    done, CFG.LEVEL, CFG.MASTER_JOBS and "all jobs mastered" or "jobs untouched", CFG.MAX_HP, CFG.MAX_MP, base))
  return done > 0
end

local statLock = false
local function lockStats()
  local base = charBase()
  if not base then return end
  for slot = 0, NUM_SLOTS - 1 do
    local p = base + slot * CHAR_STEP
    if looksReal(p) then
      for i = 0, 3 do
        emu:write8(p + 0x2E + i, CFG.STAT_VALUE)
        emu:write8(p + 0x32 + i, CFG.STAT_VALUE)
      end
    end
  end
end

local applied = false
local heldApply, heldLock = false, false

callbacks:add("frame", function()
  local f = emu:currentFrame()

  if CFG.AUTO_APPLY and not applied and f % 30 == 0 then
    applied = applyAll()
  end

  local keys = emu:getKeys()
  local L, R = 1 << C.GBA_KEY.L, 1 << C.GBA_KEY.R
  local comboApply = L | R | (1 << C.GBA_KEY.SELECT)
  local comboLock  = L | R | (1 << C.GBA_KEY.START)

  local down = (keys & comboApply) == comboApply
  if down and not heldApply then applied = applyAll() end
  heldApply = down

  down = (keys & comboLock) == comboLock
  if down and not heldLock then
    statLock = not statLock
    console:log("STAT LOCK " .. (statLock and ("ON (all four stats = " .. CFG.STAT_VALUE .. ")") or "OFF"))
  end
  heldLock = down

  if statLock and f % 15 == 0 then lockStats() end
end)

console:log("FFV meme mode loaded. Auto-applies when a party is loaded. L+R+Select = apply again, L+R+Start = stat lock.")
