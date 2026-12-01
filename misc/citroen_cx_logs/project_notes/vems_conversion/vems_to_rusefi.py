"""Convert the Untitled VEMS tune (v3.3_u004347, fw 1.1.96) into a rusEFI (uaefi_pro) tune.

Writes a NEW .msq next to this script; CurrentTune.msq is only read.

Fuel equations being matched (warm engine, no transients):
  VEMS  (VemsTune calc-model-pw_1.1.91 + gamma + warmup models):
    PW = req_fuel * VE/100 / lambdaTarget * MAP/100 * warmup * MATcorr * baro + rampup + vbatt
  rusEFI (fuel_math.cpp / speed_density.cpp, fuel_computer.h fuelDensity = 0.72):
    fuel[g] = VE/100 * (disp/cyl) * MAP / (0.28705 * Tcharge) / (stoich * lambdaTarget)
    PW = fuel / (flow_ccmin * 0.72 / 60000) + battLag(V)
Both divide by lambda target and multiply by MAP, so VE converts with one constant K,
provided rusEFI uses IAT as charge temperature (VEMS MATcorr is ~ideal gas, 100% at 20C).

The injectors changed since the VEMS days (249 cc/min -> 660 cc/min Delphi), so we match
fuel MASS, not pulse width: K and cranking mass use the old flow (what VEMS actually delivered,
assuming VEMS's dead-time model matched the old injectors); rusEFI gets the new flow and keeps
its own lag table for the Delphis.
"""
import os, re, sys
import numpy as np
from vemsdecode import VT, read_ini, parse_defs, read_cfg, conv, lambda_raw

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_CFG = os.path.expanduser(
    "~/Documents/VEMS_Files/250kW-1692/untitled-4347/backup/v3.3_u004347-A-2007.11.08-22.30.06.vemscfg")
# The tune every output starts from: everything the converter does not set is taken from it.
# Until 1 Dec 2026 this was the project's live CurrentTune.msq. TunerStudio saved over that file
# on 1 Dec 14:02 (the user opened this project on unit 330038 and ran autotune), so the base is
# now a fixed copy of the file as it was from 19 Nov (config_history/2026-11-19_13.19.56).
SRC_MSQ = os.path.join(HERE, "BASE_tune_2026-11-19.msq")
OUT_MSQ = os.path.join(HERE, "CX_Untitled_from_VEMS.msq")
OUT_MSQ_P1 = os.path.join(HERE, "CX_Untitled_from_VEMS_P1_logcrank.msq")
OUT_MSQ_P1_STROBE = os.path.join(HERE, "CX_Untitled_from_VEMS_P1_strobe.msq")
OUT_MSQ_P1_START = os.path.join(HERE, "CX_Untitled_from_VEMS_P1_firststart.msq")
# Default: the build on unit 1. CX_FW_SIGNATURE and CX_TUNE_DIR override the target firmware and
# the folder the named tunes go to, for a second TunerStudio project with its own firmware
# (16 Nov: spare 2 on the 13 Nov isr-hardening build). Rerun without them afterwards, because the
# intermediate files in vems_conversion/ follow the last run.
NEW_FW_SIGNATURE = os.environ.get("CX_FW_SIGNATURE", "rusEFI cx-p1-crash-trace.2026.11.13.uaefi_pro.2239111524")
TUNE_DIR = os.environ.get("CX_TUNE_DIR", os.path.join(HERE, ".."))
# The wiring is part of every output file name, so a tune can't be loaded for the wrong wiring
# unnoticed. "wiring-19nov" = the loom as rewired from 19 Nov 2026: coils 1-4 on B10, B11, B13, B15;
# injectors 1-4 on B1, B2, B3, B4; fuel pump relay on B17 (PINOUT.md). Earlier names: "B15B11"
# (original), "B13B10" (13-19 Nov: coils 1 and 4 on B13 and B10, coils 2 and 3 on B14 and B12).
WIRING_TAG = "wiring-19nov"

# --- engine / rusEFI constants -------------------------------------------------
DISP_L, CYL = 2.5, 4
STOICH = 14.7
RUSEFI_FUEL_DENSITY = 0.72      # g/cc, firmware/controllers/algo/fuel/fuel_computer.h
AIR_R = 0.28705                 # kJ/(kg K), rusEFI idealGasLaw
T_REF_K = 293.15                # VEMS MAT correction is 100% at 20 C
OLD_INJ_FLOW = 249.0            # cc/min, VEMS inj_size: injectors fitted when the Untitled tune was made
NEW_INJ_FLOW_RATED = 660.0      # cc/min, Delphis now fitted (250kW tune inj_size)
INJ_RATED_KPA, RAIL_DP_KPA = 300.0, 250.0   # assumed: Delphi rated at 3 bar, CX regulator 2.5 bar over manifold
# Until 20 Nov the flow was scaled to an assumed 2.5 bar at the rail: 660 x sqrt(250/300) = 600.
# The rail pressure has never been measured; user 20 Nov: "remember these are 660cc injectors".
# The rated flow is used as it is. RAIL_DP_KPA now only picks the row of the dead-time table.
NEW_INJ_FLOW = NEW_INJ_FLOW_RATED
CRANK_MAP_KPA = 95.0            # assumed MAP while cranking
# 13 Nov: the first long run (original ECU, 16 Oct firmware, CLT 10-17 C) idled at 480-590 rpm
# with the valve at 49 %, and the user found the mixture a little rich. Both are first-guess
# trims until there is a wideband: more valve opening at every temperature, and less fuel
# everywhere while running (cranking fuel is a separate table and is not touched).
# 16 Nov: with correct dwell, 8 % less fuel and (later that day) the coil grounds put right, the
# engine idles far higher on the same valve opening: spare 2 at CLT 9 C and 14.3 V did 1170 rpm at
# 48 % and 1490 rpm at 54.5 %, about 40 rpm per point (unit 1 without charging, 12.4 V: 860-1000
# rpm at 49-54 %; the valve opens further at higher battery voltage). The +10 of 13 Nov was set on
# the 540 rpm of the old ECU with the coil current running through its sensor ground.
# The user then saw about 1200 rpm on spare 2 with the +10 table (temperature and charging state
# of that run not logged) and wants it lower: 8 points less should bring that to about 900 rpm.
# A first -15 (to -5) was written to unit 1 for a few minutes and taken back: at 40 rpm per point
# it would have dropped 1200 rpm to about 600. Needs a logged warm-up to set properly.
# SD card log type. True: .teeth trigger logs as CSV (13 Nov, for the maintainer and the reboot
# hunt). False: normal logs (.mlg, 50 lines a second) - user 16 Nov, for runs without the laptop.
SD_TRIGGER_LOG = False
IDLE_AIR_ADD = 0.0              # % added to the open-loop idle valve table below (was +10, then +2, on the VEMS-era table)
# 20 Nov: spare 3 (330038) ran its first idle in the car calculating with 2.0 L instead of this
# tune's 2.5 L (seen in the log: airmass = VE x MAP x 0.5 L / RT; TunerStudio read displacement
# 2.0 and rusEFI's default warm-up table from the unit at 16:13. Cause, found the same day:
# tools/tune_vs_ecu.py passed decimal settings within 0.51 as equal, so these two were never
# written when the unit was set up from defaults on 19 Nov). So it had 20 % less running fuel
# than the VE table asks for, and the user still found it "extremely rich" at warm idle (no
# wideband reading) and wants it toned down a little. User the same day: the engine is a 2.5 L
# and the injectors are 660 cc. So: displacement stays 2.5; the 20 % it ran with goes into the
# VE trim (0.92 x 0.80 = 0.74); the "little" is the injector flow, 660 instead of 600 (-9 %).
FUEL_TRIM = 0.74                # factor on the VE table (0.92 until 20 Nov)
# Hall edge -> compression TDC #1 measured on the cam pulley as 228 CAM degrees = 456 crank deg
# (pressure test with plug 1 out; the bolt was refitted within a few degrees on 23 Oct).
# Reading it as crank degrees matched nothing; as cam degrees it matches the plugs-out
# cranking-speed dips to 0.5 deg. M1 tooth 0 is the first ring tooth after the cam edge, 2.19 deg
# later with the cam at 705.4 deg after the P1 tooth 0 (23 Oct log): 456 - 2.19. Strobe to confirm.
TRIGGER_OFFSET = 454.0

# --- which car ---------------------------------------------------------------------
# CX_CAR picks the car. "prestige" (default) is the Untitled Prestige: everything above and its
# own loom of 19 Nov. The two "car2" settings are the user's own car, car 2 (27 Nov 2026):
# a new TunerStudio project (../../CX_CAR2), the standard loom of LOOM_GUIDE.md, and
#   car2-4inj: 4 x 1200 cc on injector outputs 1-4 (how the car starts out),
#   car2-8inj: 4 x 400 cc on outputs 1-4 and the 4 x 1200 cc moved to the second stage
#                (B2, B1, B8, B9), staged injection on (user: "4x 1200cc and 4x400cc eventually,
#                but it will start off with only 4x1200cc on inj 1-4, will become 5-8 when the
#                double injector setup and the ETB come into existence").
# Maps: Untitled's VEMS tune ends at 110 kPa (no boost rows). The other VEMS file in the folder,
# 250kW (660 cc injectors, required fuel 4.0 ms), runs to 280 kPa with boost retard and lambda
# down to 0.79, so the car 2 maps come from that file, without the Prestige's VE trim: at
# idle (1000 rpm, 36-40 kPa) the 250 kW map already asks 20-27 % less fuel than Untitled's, which is
# what the Prestige needed (0.74). Trigger, coils, idle valve and the cranking safeguards are the
# Prestige's. Nothing of it has run on this car: strobe the trigger angle, calibrate the throttle.
CAR = os.environ.get("CX_CAR", "prestige")
assert CAR in ("prestige", "car2-4inj", "car2-8inj"), CAR
RJ = CAR != "prestige"
LAMBDA_KPA_FILL = {10, 25, 36, 40, 50, 56, 105, 110}
IGN_KPA_FILL = {25, 35, 45, 105}
SECOND_INJ_FLOW = None          # cc/min of the second injector set; None = one set only
if RJ:
    SRC_CFG = os.path.expanduser(
        "~/Documents/VEMS_Files/250kW-1692/250kW_II_v3.3_n001692-A-2007.11.08-00.29.51.vemscfg")
    OLD_INJ_FLOW = 660.0        # VEMS inj_size in that file (bytes 2, 148)
    FUEL_TRIM = 1.0
    LAMBDA_KPA_FILL = {40, 60, 70, 100, 130, 220, 250, 280}
    IGN_KPA_FILL = {100, 125, 160, 200}
    if CAR == "car2-4inj":
        NEW_INJ_FLOW_RATED = NEW_INJ_FLOW = 1200.0
        WIRING_TAG = "standard-loom_4inj-1200"
    else:
        NEW_INJ_FLOW_RATED = NEW_INJ_FLOW = 400.0
        SECOND_INJ_FLOW = 1200.0
        WIRING_TAG = "standard-loom_8inj-400-1200"
    _mid = os.path.join(HERE, "car2")
    os.makedirs(_mid, exist_ok=True)
    OUT_MSQ = os.path.join(_mid, CAR + "_from_VEMS.msq")
    OUT_MSQ_P1 = os.path.join(_mid, CAR + "_P1_logcrank.msq")
    OUT_MSQ_P1_STROBE = os.path.join(_mid, CAR + "_P1_strobe.msq")
    OUT_MSQ_P1_START = os.path.join(_mid, CAR + "_P1_firststart.msq")
    NEW_FW_SIGNATURE = os.environ.get("CX_FW_SIGNATURE", "rusEFI cx-p1-isr-hardening.2026.11.13.uaefi_pro.2239111524")
    TUNE_DIR = os.environ.get("CX_TUNE_DIR", os.path.join(HERE, "..", "..", "CX_CAR2"))

defs = parse_defs(read_ini(os.path.join(VT, "vemsTune-v3-1.1.96.ini"), []))
hdr, raw = read_cfg(SRC_CFG)


def v(name, i=None):
    key = f"{name}[{i}]" if i is not None else name
    r = raw[key][0]
    return conv(defs[re.sub(r'\[.*', '', name)], r) if name in defs else r


def table(letter, nrows):
    rows = [raw[f"{letter}[{i:X}]"] for i in range(nrows)]
    return np.array(rows, dtype=float), np.array(raw[f"{letter}[r]"], float), np.array(raw[f"{letter}[k]"], float)


def interp2(tab, xb, yb, x, y):
    """Bilinear lookup, clamped at the edges (VEMS and rusEFI both clamp). tab[y][x]."""
    x = np.clip(x, xb[0], xb[-1]); y = np.clip(y, yb[0], yb[-1])
    col = np.array([np.interp(x, xb, tab[r]) for r in range(len(yb))])
    return float(np.interp(y, yb, col))


# --- VEMS tables (rows = kPa / TPS, cols = rpm / temp; HIGHBOOST => kPa = raw*2) --
ve_v, ve_rpm, ve_kpa = table('j', 14); ve_rpm *= 100; ve_kpa *= 2
lam_raw, lam_rpm, lam_kpa = table('l', 8); lam_rpm *= 100; lam_kpa *= 2
lam_v = lambda_raw(lam_raw)
ign_raw, ign_rpm, ign_kpa = table('n', 12); ign_rpm *= 100; ign_kpa *= 2
ign_v = ign_raw * 0.25
mat_raw, mat_temp, mat_tps = table('e', 8); mat_v = (mat_raw + 272) * 0.25; mat_temp -= 100; mat_tps *= 0.392

req_fuel = v('req_fuel')                                   # ms
crank_ve = v('crank_ve')                                   # %
warm_bins = np.array([raw[f"clt_range[{i}]"][0] - 100 for i in range(10)], float)
warm_pct = np.array([v('warmup_clt', i) for i in range(10)])
crank_bins = np.array([raw[f"cranking_clt_range[{i}]"][0] - 100 for i in range(4)], float)
crank_pct = np.array([v('crank_enrich', i) for i in range(4)])
ase_pct = np.array([v('afterstart_enrich', i) for i in range(4)])
# cfg names awe_time_cold/warm = ini ase_cold_time/ase_hot_time: U08 * 4 engine cycles,
# anchored at -40 C and 77 C (vemsTune-v3-1.1.96.ini dialog labels)
awe_cold, awe_warm = raw['awe_time_cold'][0] * 4, raw['awe_time_warm'][0] * 4
AWE_COLD_C, AWE_WARM_C = -40.0, 77.0
warmup_map_scale = v('warmup_map_scale') / 100

# --- K: rusEFI VE = K * VEMS VE --------------------------------------------------
# VEMS fuel mass was delivered by the OLD injectors, so K and cranking mass use OLD_INJ_FLOW;
# rusEFI then turns mass into pulse width with the NEW injector flow and its own lag table.
flow_g_per_ms = OLD_INJ_FLOW * RUSEFI_FUEL_DENSITY / 60000.0
K = (req_fuel / 100.0) * T_REF_K * AIR_R * STOICH * flow_g_per_ms / (DISP_L / CYL) * 100.0 / 100.0
# derivation: req_fuel*VEv/100*MAP/100*Tref/T  ==  VEr/100*Vc*MAP/(R*T)/(stoich)/flow
#   => VEr = VEv * req_fuel/100 * Tref * R * stoich * flow / Vc


# --- VEMS dead time (calc-model-pw_1.1.91, traditional mode, config11 bit1 = 0) ----
def vems_lag_ms(vb):
    injopen, battfac = v('injopen'), v('battfac')
    injocfuel, rampup_bf = v('injocfuel'), v('injrampup_battfac')
    ramp4 = 1.0 if vb <= 7 else 1 - (rampup_bf * (vb - 7) / 4096 / 30)
    ramp2 = ramp4 * injocfuel / 1000 * 2 / 3            # used whenever PW > ramp2*2/3 (~0.33 ms)
    vb2 = min(injopen + battfac, 3840)
    vb1 = injopen - battfac if injopen > battfac else 0
    vbatt = np.interp(vb, [7, 19], [vb2, vb1]) / 1000   # VemsTune interpolate(): assume clamped
    return ramp2 + vbatt


# --- VEMS cranking fuel, mg per cylinder per cycle -----------------------------
def vems_lambda(rpm, kpa):
    return interp2(lam_v, lam_rpm, lam_kpa, rpm, kpa)


def vems_matcorr(iat, tps=0.0):
    return interp2(mat_v, mat_temp, mat_tps, iat, tps) / 100


def vems_crank_mg(clt, iat=None, kpa=CRANK_MAP_KPA):
    iat = clt if iat is None else iat
    warm = np.interp(clt, warm_bins, warm_pct) - 100
    mapscale = np.interp(kpa, [30, 100], [1, warmup_map_scale])
    w = (100 + warm * mapscale) / 100 * np.interp(clt, crank_bins, crank_pct) / 100
    pw = req_fuel * crank_ve / 100 / vems_lambda(250, kpa) * kpa / 100 * w * vems_matcorr(iat)
    return pw * flow_g_per_ms * 1000, pw


# --- msq editing ----------------------------------------------------------------
msq = open(SRC_MSQ, encoding="ISO-8859-1").read()
changes = []


def fmt(x, digits):
    return f"{x:.{digits}f}"


def set_const(name, values, digits=None, note=""):
    global msq
    m = re.search(r'(<constant\b[^>]*\bname="%s"[^>]*>)(.*?)(</constant>)' % re.escape(name), msq, re.S)
    if not m:
        raise KeyError(name)
    open_tag, old = m.group(1), m.group(2)
    if digits is None:
        dm = re.search(r'digits="(\d+)"', open_tag); digits = int(dm.group(1)) if dm else 2
    if isinstance(values, str):
        new = values
    else:
        arr = np.atleast_2d(np.array(values, dtype=float))
        if arr.size == 1 and '\n' not in old:
            new = fmt(arr.flat[0], max(digits, 1))
        else:
            if arr.shape[0] == 1 and 'cols="1"' in open_tag:
                arr = arr.T
            lines = ["         " + " ".join(fmt(x, max(digits, 1)) for x in row) + " " for row in arr]
            new = "\n" + "\n".join(lines) + "\n      "
    msq = msq[:m.start(2)] + new + msq[m.end(2):]
    changes.append((name, " ".join(old.split())[:70], " ".join(new.split())[:70], note))


# VE: rpm bins = VEMS's 16; load bins = VEMS's 14 + two interpolated (surface unchanged)
r_ve_rpm = ve_rpm.copy()
r_ve_kpa = np.array(sorted(set(ve_kpa) | {65.0, 105.0}))
assert len(r_ve_rpm) == 16 and len(r_ve_kpa) == 16
r_ve = np.array([[FUEL_TRIM * K * interp2(ve_v, ve_rpm, ve_kpa, r, k) for r in r_ve_rpm] for k in r_ve_kpa])
set_const("veRpmBins", r_ve_rpm, note="VEMS j[r]")
set_const("veLoadBins", r_ve_kpa, note="VEMS j[k]*2 + 65,105")
# Cells measured with the lambda sensor (Prestige, four logs of 1 Dec 2026: hot, throttle still for
# a second, enrichments off; fuel needed / fuel given, closed-loop correction counted in):
#   1000 rpm at 36 and 40 kPa (idle): 1.00, 1.00 (16,000 and 18,000 samples) - left alone
#   500 rpm at 40 kPa: 0.93 (26,000 samples, the low hot idle of the 14:44 run); at 36 kPa: 0.99
#   1200 rpm at 36, 40, 46, 50 kPa: 1.08, 1.03, 1.10, 1.11; 1000 rpm at 46 and 50 kPa: 1.11, 1.06
#   and after throttle openings the mixture sits at lambda 1.17-1.22 at 1550 rpm and 44 kPa.
# So the cells just above idle are short. TunerStudio's autotune of 13:46 had raised the same
# cells by 3 to 12 percent; I set that aside as transients, wrongly for these cells.
# Applied with some reserve: +8 % at 1200 and 1500 rpm from 36 to 56 kPa and at 1000 rpm from 46
# to 56 kPa; -4 % at 500 rpm, 36 to 46 kPa. Everything else as converted.
if not RJ:
    for _y, _k in enumerate(r_ve_kpa):
        for _x, _r in enumerate(r_ve_rpm):
            if (_r in (1200.0, 1500.0) and 36 <= _k <= 56) or (_r == 1000.0 and 46 <= _k <= 56):
                r_ve[_y, _x] *= 1.08
            elif _r == 500.0 and 36 <= _k <= 46:
                r_ve[_y, _x] *= 0.96
    # Fifth log (15:45, 16,000 steady hot samples at idle on the table above): fuel needed / given
    # is 1.04-1.05 everywhere from 760 rpm up (33-38 kPa), 0.94-1.01 at 700-760 rpm and 0.88-0.91
    # at 600-700 rpm (37-42 kPa, radiator fan running, battery 12.7-13.1 V). Part of the low-speed
    # richness may be the opening-time table over-allowing at low voltage; it cannot be told apart
    # here, and at idle the two go together. So: 4 % more in the 1000 rpm column from 30 to 40 kPa,
    # a further 10 % less in the 500 rpm column from 36 to 46 kPa.
    for _y, _k in enumerate(r_ve_kpa):
        for _x, _r in enumerate(r_ve_rpm):
            if _r == 1000.0 and 30 <= _k <= 40:
                r_ve[_y, _x] *= 1.04
            elif _r == 500.0 and 36 <= _k <= 46:
                r_ve[_y, _x] *= 0.90
set_const("veTable", np.round(r_ve, 1), 1, note=f"VEMS VE * K (K={K:.4f}) * trim {FUEL_TRIM}")

# Lambda target (AFR display, 0.1 AFR resolution): all VEMS bins present => same surface
r_l_rpm = np.array(sorted(set(lam_rpm) | {1500, 3000, 4500, 5000, 5500, 6500, 7000, 7500}), float)
r_l_kpa = np.array(sorted(set(lam_kpa) | LAMBDA_KPA_FILL), float)
assert len(r_l_rpm) == 16 and len(r_l_kpa) == 16, (r_l_rpm, r_l_kpa)
r_lam = np.array([[vems_lambda(r, k) for r in r_l_rpm] for k in r_l_kpa])
set_const("lambdaRpmBins", r_l_rpm, note="VEMS l[r] + fill")
set_const("lambdaLoadBins", r_l_kpa, note="VEMS l[k]*2 + fill")
set_const("lambdaTable", np.round(r_lam * STOICH, 1), 1, note="VEMS lambda * 14.7")

# Ignition: all VEMS bins present, extra rpm beyond 6000 = clamped VEMS values
r_i_rpm = np.array(sorted(set(ign_rpm) | {750, 1250, 6500, 7000}), float)
r_i_kpa = np.array(sorted(set(ign_kpa) | IGN_KPA_FILL), float)
assert len(r_i_rpm) == 16 and len(r_i_kpa) == 16, (r_i_rpm, r_i_kpa)
r_ign = np.array([[interp2(ign_v, ign_rpm, ign_kpa, r, k) for r in r_i_rpm] for k in r_i_kpa])
# Starting and idle timing: the factory curve (Prestige, 1 Dec 2026).
# History of the day: the old, wrong trigger angles fired 18-22 deg early and the car "started much
# more easily"; with the true angle it fired and died. 20 deg cranking advance and 20-24 deg
# catching cells were tried at 13:41 and 15:07; what cured the dying was air (idle valve 50 %
# while cranking, 15:07). User, 15:17: "should we go back to factory start ignition settings?
# they're tried and tested". The factory unit (curves A and B, vems_conversion/ignition_compare.py,
# from the Vraagbaak / Citroen LA 8 + LD 4, middle of the tolerance band) gives about 10 deg
# while cranking (no vacuum) and 26.5 deg as soon as the manifold is under about 77 kPa, at any
# speed up to 1000 rpm: so it too gives the engine a lot of advance the moment it catches, and
# 26.5 deg at idle where the VEMS map has 19. Taken over for 500, 750 and 1000 rpm; 1250 rpm is
# the mean of that and the VEMS 1500 rpm value so there is no dip. From 1500 rpm the VEMS map
# stays (it is 7-12 deg behind the factory curve at light load: to be looked at separately).
A_MID = [(0, 10.25), (1000, 10.35), (1620, 24.75), (2520, 30.5), (4500, 25.35), (5000, 25.1)]
B_MID_KPA = [(-1, 16.2), (70.0, 16.2), (77.4, 16.2), (80.0, 13.4), (90.0, 2.0), (93.4, 0.0), (200, 0.0)]
def factory_advance(rpm, kpa):
    return float(np.interp(rpm, *zip(*A_MID)) + np.interp(kpa, *zip(*B_MID_KPA)))
FACTORY_START = not RJ
START_ADVANCE = None                       # the 20 deg trial of 13:41 is withdrawn
if FACTORY_START:
    _c1500 = list(r_i_rpm).index(1500.0)
    for _y, _k in enumerate(r_i_kpa):
        for _x, _r in enumerate(r_i_rpm):
            if _r <= 1000:
                r_ign[_y, _x] = round(factory_advance(_r, _k), 1)
            elif _r == 1250:
                r_ign[_y, _x] = round((factory_advance(1000, _k) + r_ign[_y, _c1500]) / 2, 1)
set_const("ignitionRpmBins", r_i_rpm, note="VEMS n[r] + fill")
set_const("ignitionLoadBins", r_i_kpa, note="VEMS n[k]*2 + fill")
set_const("ignitionTable", np.round(r_ign, 1), 1, note="VEMS n * 0.25")

# Injectors
set_const("injector_flow", [NEW_INJ_FLOW], 2,
          note=f"{'first injector set,' if RJ else 'Delphi'} {NEW_INJ_FLOW_RATED:.0f} cc/min as rated (rail pressure not measured)")
set_const("injectorCompensationMode", '"None"', note="CX regulator is manifold-referenced")
# VEMS's dead-time model described the old injectors, so it is reported only. rusEFI's
# (generic default) lag table stays, but with "None" the firmware looks up the 206.8 kPa row
# (getFuelDifferentialPressure is unexpected), so make both rows the curve at the real rail dP.
lag_bins = [6.0, 8.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0]
lag = [round(vems_lag_ms(b), 3) for b in lag_bins]
m_lag = re.search(r'name="injector_battLagCorrTable"[^>]*>(.*?)</constant>', msq, re.S)
cur_lag = np.array(m_lag.group(1).split(), float).reshape(2, 8)
press = np.array([206.8, 413.7])
lag_at_dp = cur_lag[0] + (cur_lag[1] - cur_lag[0]) * (RAIL_DP_KPA - press[0]) / (press[1] - press[0])
set_const("injector_battLagCorrTable", [np.round(lag_at_dp, 2)] * 2, 2,
          note=f"generic default curve at {RAIL_DP_KPA:.0f} kPa in both rows - replace with Delphi data")

# Charge temperature = IAT (VEMS used MAT only)
for n in ("tChargeMinRpmMinTps", "tChargeMinRpmMaxTps", "tChargeMaxRpmMinTps", "tChargeMaxRpmMaxTps"):
    set_const(n, [1.0], 3, note="1.0 = IAT only, like VEMS")

# Warmup (running) - VEMS warmup_clt at low load (map scaling = 1 below 30 kPa)
clt_bins = np.arange(-40, 111, 10, dtype=float)
set_const("cltFuelCorrBins", clt_bins, note="unchanged")
set_const("cltFuelCorr", np.round(np.interp(clt_bins, warm_bins, warm_pct) / 100, 2), 2, note="VEMS warmup_clt")

# Cranking fuel: fixed mass table. base = VEMS at 20 C, coef(CLT) = VEMS(CLT)/VEMS(20 C)
base20, pw20 = vems_crank_mg(20.0)
cbins = np.array([-20.0, -10.0, 5.0, 20.0, 35.0, 50.0, 65.0, 90.0])
coef = np.array([vems_crank_mg(t, iat=min(t, 20.0))[0] for t in cbins]) / base20
if RJ:
    # Cranking fuel is what the engine needs, not what the injectors are: take the amounts that
    # start the Prestige's 2.5 (Untitled's VEMS figures, 86.7 mg at 20 C before the trim below) instead
    # of the 250kW file's 104.5 mg. The Prestige flooded warm on 58-82 mg before its trim.
    base20 = 86.7
    coef = np.array([2.27, 1.82, 1.31, 1.00, 0.80, 0.64, 0.51, 0.46])
set_const("crankingFuelBins", cbins, note="unchanged")
set_const("crankingFuelCoef", np.round(coef, 2), 2, note="VEMS crank fuel(CLT)/crank fuel(20C)")
# mild taper over the first engine cycles (rusEFI counts 720 deg cycles with this trigger)
# so a long crank does not keep flooding; VEMS had no taper
# 19 Nov 2026 (user: "Yes, both" to flood-clear and a cranking fuel trim). Log 13:14 that day: two
# start attempts at CLT 24 C put in 58-82 mg per cylinder per cycle, about twice what the air
# needs, 160 injections without a run: flooded. Before: taper 1 1 1 0.92 0.85 0.80 0.75 0.70, no
# trim. Now 15 % less from the first cycle and down to 45 % by the eighth, so a long crank ends
# near the amount the air needs instead of twice that. Cold starts at 8 C were immediate on the
# old values; watch the first cold start on these.
CRANK_FUEL_TRIM = 0.85
crank_taper = np.array([1.0, 1.0, 0.90, 0.80, 0.70, 0.60, 0.50, 0.45])
set_const("crankingCycleBaseFuel", np.tile(np.round(base20 * CRANK_FUEL_TRIM * crank_taper, 1), (4, 1)), 1,
          note=f"VEMS cranking @20C, {CRANK_MAP_KPA:.0f} kPa, x{CRANK_FUEL_TRIM}, tapered over cycles 3-8")
# Flood-clear: no cranking fuel with the throttle wide open. Full fuel up to 57 % (the user gives
# some throttle while cranking), half at 71 %, none from 86 %. Bins 0 14 29 43 57 71 86 100 %.
set_const("crankingTpsCoef", [1.0, 1.0, 1.0, 1.0, 1.0, 0.5, 0.0, 0.0], 2, note="flood-clear: no cranking fuel from 86 % throttle")
set_const("crankingTimingAngle", [v('ign_crank_advance')], 0, note="VEMS ign_crank_advance = the factory's 10 deg")
set_const("crankingInjectionMode", '"Sequential"', note="VEMS cranked individually; phase known at first sync")
set_const("cranking_rpm", [450], 0, note="RPM updates once per 720 deg with this trigger")
# VEMS primep = 0; rusEFI default primes 140 mg/injector at 20 C on top of cranking fuel
set_const("primeValues", [300, 200, 120, 70, 40, 20, 0, 0], 0, note="reduced prime, bins -40..100 C")

# After-start: VEMS afterstart_enrich(CLT), linear taper over ase time (engine cycles).
# rusEFI's revolutionCounterSinceStart steps once per 720 deg with the CX trigger, so the
# duration bins are engine cycles too.
pc_clt = np.array([-20.0, 0.0, 20.0, 40.0, 60.0, 80.0])
pc_rev = np.array([0.0, 100.0, 200.0, 300.0, 400.0, 500.0])
ase = np.interp(pc_clt, crank_bins, ase_pct) / 100
dur_rev = np.interp(pc_clt, [AWE_COLD_C, AWE_WARM_C], [awe_cold, awe_warm])
pcf = np.array([[1 + (a - 1) * max(0.0, 1 - rv / d) for rv in pc_rev] for a, d in zip(ase, dur_rev)])
set_const("postCrankingCLTBins", pc_clt, note="")
set_const("postCrankingDurationBins", pc_rev, note="engine cycles")
# Hot restart (Prestige, 1 Dec 2026, 15:32 log; user: "running very lean immediately"): started
# at 82 C after standing hot (air sensor 45 C), lambda read 1.10 at 20 s after the start and 1.06
# at 45 s, then came right. VEMS's after-start enrichment is over within 14 s on a hot engine.
# The 80 C row (used for everything hotter) now holds 15 % and tapers over 500 engine cycles,
# about 80 s at idle. A start at 63 C the same day showed no lean phase, so the 60 C row stays.
if not RJ:
    assert pc_clt[-1] == 80.0
    pcf[-1] = np.maximum(pcf[-1], [1.15, 1.13, 1.10, 1.07, 1.04, 1.00])
set_const("postCrankingFactor", np.round(np.maximum(pcf, 1.0), 2), 2, note="VEMS afterstart, linear taper")

# Engine dimensions, looked up 1 Dec 2026 at the user's word ("you can look up the numbers for the
# 2500cc cx engines (M25)"): bore x stroke 93 x 92 mm for every M25; compression 8.75 for the
# naturally aspirated M25/659 (138 PS at 5000, 206-211 Nm at 4000 depending on the source), about
# 7.75 for the turbo M25/662 (168 PS, 294 Nm at 3250; sources also give 7.7, 8 and 8.5).
# The bore sets the knock frequency once knock detection is switched on (about 6.2 kHz for 93 mm);
# rusEFI's default was 87.5. The compression figure is for reference only in this firmware.
set_const("cylinderBore", [93.0], 2, note="M25: 93 x 92 mm")
if not RJ:
    set_const("compressionRatio", [8.75], 2, note="M25/659; reference only")
# Misc
set_const("rpmHardLimit", [round(v('rev_limit'), -1)], 0, note="VEMS rev_limit")
set_const("fanOnTemperature", [v('fan_temp')], 0, note="VEMS fan_temp")
set_const("fanOffTemperature", [v('fan_temp') - v('fan_hyst')], 0, note="VEMS fan_temp - hyst")
# Lambda input. "yes" makes the ECU listen to the wideband controller on the board (rusEFI type,
# CAN id 0x190, sensor on connector E); with "no" the Lambda channel stays 0.
# 1 Dec 2026, user: "We've placed the WBO2" on the Prestige, and logging lambda is the first
# priority (CO meter out of range, 3.5 % needed for the APK). User, same day: "it's a bosch
# 4.9 on the default input", i.e. connector E. car 2 has no sensor yet.
WIDEBAND_FITTED = not RJ
set_const("enableAemXSeries", '"yes"' if WIDEBAND_FITTED else '"no"',
          note="lambda sensor on the board's own controller (connector E)" if WIDEBAND_FITTED else "no lambda sensor fitted yet")
set_const("globalTriggerAngleOffset", [TRIGGER_OFFSET], 0, note="228 cam deg = 456 crank to compression TDC #1, minus 2.19 to tooth 0; strobe")
set_const("fixedTiming", [10.0], 2, note="used when timingMode = fixed (strobe check)")
# Pin the modes the variants below change, so the output does not depend on which tune
# CurrentTune.msq last was (it is now itself a converted tune).
set_const("timingMode", '"dynamic"', note="variants set fixed")
set_const("isInjectionEnabled", '"disabled"', note="enable after the trigger angle is checked")
set_const("isIgnitionEnabled", '"disabled"', note="enable after the trigger angle is checked")

# Closed-loop fuel correction at idle (Prestige, 1 Dec 2026). The lambda sensor (LSU 4.9 on
# connector E) read for the first time on 1 Dec: idle lambda 1.00-1.02 cold, 0.98 at 65-72 C and
# 0.88 at 85-91 C on an unchanged fuel table, so the mixture drifts about 10 % richer as the
# engine gets fully hot (cause open: petrol boiling out of the oil, or intake air heating up).
# The APK needs under 3.5 % CO at hot idle. Let the ECU hold the target (0.976) there by itself:
# it may take away up to 15 % and add up to 5 %, below 1000 rpm, above 60 C, from 60 s after the
# start. The lower lambda limit for correcting goes from 12.0 to 11.0 AFR so that it still works
# at 0.82. The other regions keep their 5 %. car 2 has no sensor yet.
if not RJ:
    set_const("fuelClosedLoopCorrectionEnabled", '"enabled"', note="hold lambda at the target at hot idle (APK)")
    set_const("stft_cellCfgs1_maxAdd", [10.0], note="idle region: add at most 10 % (5 until the 15:32 log: lean after a hot start)")
    set_const("stft_startupDelay", [30], 0, note="start correcting 30 s after the start (was 60; the sensor reads from about 20 s)")
    set_const("stft_cellCfgs1_maxRemove", [15.0], note="idle region: take away at most 15 %")
    set_const("stft_minAfr", [11.0], note="keep correcting down to 11.0 AFR (was 12.0)")

# Throttle acceleration enrichment (Prestige, 1 Dec 2026; user: "lambda leans out massively when
# you touch the accelerator"; "I think we need some tps acceleration enrichment. no feedback loop
# is going to be fast enough").
# It was never active before 15:07: its look-back time was 0, which switches it off.
# How this firmware measures throttle movement (seen in the 15:11 log, channels "TPS AE from/to"):
# it compares consecutive throttle samples 50 ms apart and takes the largest step within the
# look-back time. So the threshold is a step per 50 ms, and the table is looked up with "from"
# and "to" only a few percent apart. My first cut of 15:07 (threshold 3, table for the whole
# movement) therefore fired only on hard stabs and then added about 0.2 ms: too little.
# Now: active from 1 % per 50 ms (20 %/s), for the movement plus 0.3 s. Extra pulse about
# 0.35 ms per percent of step near closed throttle, less further open, at most 3 ms, fading with
# engine speed. Measured need (logs of 1 Dec): 0 to 12 % in 0.3 s at 780 rpm (steps of 1.9 %)
# left lambda at 1.27 for half a second, a shortfall of about 0.5 ms a pulse; 0 to 22 % in 0.3 s
# (steps of 4 to 9 %) left 1.5-1.7, about 2 ms. To be trimmed from the next throttle openings.
if not RJ:
    set_const("accelEnrichmentMode", '"MS Adder"', note="table is extra pulse width in ms")
    set_const("tpsAccelLookback", [0.3], note="was 0 = off")
    set_const("tpsAccelEnrichmentThreshold", [1.0], note="active from a 1 % throttle step between 50 ms samples")
    _ae_bins = [0.0, 2.0, 5.0, 10.0, 20.0, 40.0, 70.0, 100.0]
    # 15:32 log, 11 openings with this table at 0.35 ms per percent and a 3 ms cap: lambda went
    # rich first (0.70-0.83 at 0.4-0.5 s), then lean (1.13-1.25 at 1-2 s) on the short cells above
    # idle. Halved, cap 2 ms; the lean part is dealt with in the fuel table.
    _ae_k = [0.18, 0.18, 0.15, 0.12, 0.08, 0.04, 0.02, 0.0]        # ms per percent of step, by "from"
    _ae = [[round(min(2.0, _ae_k[_f] * (_to - _from)), 2) if _to > _from else 0.0
            for _f, _from in enumerate(_ae_bins)] for _to in _ae_bins]    # rows "to", columns "from"
    set_const("tpsTpsAccelFromRpmBins", _ae_bins, note="throttle from, %")
    set_const("tpsTpsAccelToRpmBins", _ae_bins, note="throttle to, %")
    set_const("tpsTpsAccelTable", _ae, 2, note="extra pulse in ms for the largest 50 ms throttle step")
    set_const("tpsTspCorrValuesBins", [650, 800, 3750, 7000], note="rpm")
    set_const("tpsTspCorrValues", [1.0, 1.0, 0.4, 0.3], 2, note="enrichment fades with engine speed")

# Starting blockers / risks found in review
set_const("ignKeyAdcChannel", '"NONE"', note="C3 AUX2 with divider 0 read 0 V -> fuel+spark cut, main relay off")
set_const("isPhaseSyncRequiredForIgnition", '"no"', note="spark before phase: COPs fire in pairs until the cam gives phase")
set_const("enableSoftwareKnock", '"disabled"', note="uncalibrated, up to 20 deg retard; VEMS knock retard was 0")
# Diagnostics for the watchdog resets of 23 Oct (no SD card fitted, so no fail report file):
# after a hard fault, the next boot shows its type/address in TunerStudio instead of only
# "Watchdog Reset detected!". Resolve the address with the matching ELF on the build machine.
set_const("rethrowHardFault", '"yes"', note="report hard-fault address at next boot")
# 30 Oct: the ECU reboots as the engine catches, with the laptop on USB. With USB connected the
# firmware hands the card to the PC (sdModeSelector, mmc_card.cpp) and stops logging, so force
# ECU logging: every boot then leaves an MLG + tooth log on the card, laptop or not.
set_const("alwaysWriteSdCard", '"yes"', note="log to SD even when USB is connected")
# 6 Nov: Trigger (.teeth) SD mode was for the crash-fix build on a spare unit with a card. Back
# on the 16 Oct firmware (no card in that ECU) the SD logger writes normal MLG logs again.
# 13 Nov: tooth logs for the rusEFI maintainer. Trigger mode writes re_<n>.teeth files (CSV
# text with this setting), one per stretch of trigger events, closed 3 s after the last event.
# No .mlg log is written to the card in this mode. Set back to "Full MLG" / "Binary" afterwards.
if SD_TRIGGER_LOG:
    set_const("sdTriggerLog", '"Trigger"', note="SD writes .teeth trigger logs (for the maintainer)")
    set_const("sdTriggerLogCsv", '"CSV"', note=".teeth content as CSV text")
else:
    set_const("sdTriggerLog", '"Full MLG"', note="SD writes normal logs (re_*.mlg) at sdCardLogFrequency")
    set_const("sdTriggerLogCsv", '"Binary"', note="only used for trigger logs")

# Cable throttle, one TPS: switch off the UAEFI drive-by-wire defaults. The secondary TPS on C14
# (nothing connected) made the TPS fail its correlation check (code 2135) and read 0; the pedal
# inputs gave code 2137; ETB control with no motor can trip "ETB jammed" -> 1500 rpm limit.
set_const("tps1_2AdcChannel", '"NONE"', note="single TPS (was C14 TPS2 -> code 2135, TPS read 0)")
set_const("throttlePedalPositionAdcChannel", '"NONE"', note="no pedal sensor (code 2137)")
set_const("throttlePedalPositionSecondAdcChannel", '"NONE"', note="no pedal sensor (code 2137)")
set_const("etbFunctions1", '"None"', note="no electronic throttle (avoids ETB-jammed 1500 rpm limit)")
set_const("etbFunctions2", '"None"', note="no electronic throttle")

# Idle air: Bosch 0 280 140 516 rotary idle actuator (2-pin, one coil against a spring; ordered
# 23 Oct, replaces the thermal auxiliary air valve) between main-relay +12 V and B18 (low side,
# flyback D3). Open loop until it is fitted and the throttle stop is set. 200 Hz is a starting
# point (forum advice spans ~100-300 Hz): raise it if the valve buzzes or hunts.
set_const("idle_solenoidPin", '"B18 VVT2 or Idle or Low Side output 2 or injector 8 (has flyback D3)"',
          note="Bosch 0 280 140 516, other pin to main-relay +12 V")
set_const("idle_solenoidFrequency", [200], 0, note="starting point for a Bosch rotary valve - check on the car")
# at cltIdleCorrBins -40, -10, 10, 40, 60, 90, 110, 140 C
# 19 Nov 2026 (user: 1400 rpm cold is too high, 1100 is enough; about 900 rpm at 60 C, 850 at 75 C).
# From the logs: 49-52 % gave 1300-1400 rpm at 9-23 C (spare 2, three cylinders, 23 deg), 46 % gave
# 1100 rpm at 39 C (unit 1, 20 deg): roughly 40-60 rpm per point. Before: 62 57 52 46 42 37 37 37.
# Nothing is measured above 45 C, and on four cylinders the same opening will idle faster.
# User, same day: "52%-ish at -10C" (taken as is: nothing is logged below 8 C) and "47% ish at 60C
# unless you have good data that contradicts that". Data does: the 16 Nov strobe runs at fixed
# timing idled at about 720 rpm with the valve near 40 % at 70 C and about 890 rpm near 45 % at
# 48 C; the ignition table adds roughly 150-200 rpm over fixed timing. 47 % at 60 C would be near
# 1150 rpm, so 60 C stays at 42 %.
# User again: that run idled at 750 rpm at 60 C, too low. It was the strobe run at fixed 10 deg; with
# the table's 20 deg the same opening idles about 100 rpm faster (890 rpm at 44 %, 50 C, fixed
# timing against 1020-1100 rpm at 45-46 %, 39-44 C, table timing). So 42 % at 60 C would be about
# 850, 44 % about 930: 44 % taken, leaning to the user's side of the 900 target.
# 1 Dec 2026, first log with the true trigger angle (463) and lambda (DataLogs/2026-12-01_13.46.57):
# 871 rpm at 44.0 % and 60 C, 815 rpm at 43.0 % and 67 C, 708 rpm at 42.0 % and 90 C (the table's
# 40 plus the 2 % the firmware adds). The user's aim (19 Nov) is about 850 hot: 2 points more from
# 90 C up. Before: 56 52 47 45 44 40 40 40.
# Second log of 1 Dec (14:44): 842 rpm at 44.3 % and 60 C, but only 710 rpm at 42.5 % and 83 C
# and 740 rpm at 44 % and 90 C: the valve passes less air hot (its coil resistance rises with
# temperature), so the hot end needs more duty than the 60 C point. 46 from 90 C up.
# Third log (15:11), 46 from 90 C: 850-870 rpm at 86-92 C on 18-19 deg. With the factory's 26.5 deg
# at idle the same air will idle faster (16 Nov: about 150 rpm for 10 deg), so 2 points come off
# the whole running table. Before: 56 52 47 45 44 46 46 46. The cranking table is not changed.
# Fourth log (15:32, factory idle timing): 720-740 rpm at 80-84 C with the valve at 43.5 %, 845-863
# at 89-91 C with 46.0 % (the table value plus the firmware's 2). So 26.5 deg against 18.5 is worth
# about 2 points, as allowed for, but between 60 and 90 C the table dips where the valve already
# passes less air. 60 C goes to 44 as well. Before: 54 50 45 43 42 44 44 44.
# Fifth log (15:45): 805-865 rpm at 84-92 C with 46.0-46.2 % (table 44), but 670-770 rpm whenever
# the radiator fan runs (battery down to 12.8 V). The ECU does not switch or see that fan, so it
# cannot add air for it; closed-loop idle control would, and is not set up yet. Until then 2 points
# more from 60 C up: about 900 rpm without the fan, about 780 with it.
# Before: 54 50 45 43 44 44 44 44.
# Sixth log (15:57): 905-918 rpm at 85-86 C with 48 % (table 46), lambda 0.976-0.979, correction 0.
# With closed-loop idle control (below) this table is the starting point the controller trims
# from, so it should give the target by itself: back to 44 from 60 C up (about 850 rpm, fan off).
# Before: 54 50 45 43 46 46 46 46.
# 16:03 log: closed-loop idle control cannot work on this firmware (see CLOSED_LOOP_IDLE below), so
# the table carries the idle alone again: back to 46 from 60 C up, the 15:56 state (905-918 rpm
# hot with the fan off, about 780 with it on). Before: 54 50 45 43 44 44 44 44.
IDLE_VALVE_TABLE = (54.0, 50.0, 45.0, 43.0, 46.0, 46.0, 46.0, 46.0)
idle_pos = [p + IDLE_AIR_ADD for p in IDLE_VALVE_TABLE]
set_const("cltIdleCorrTable", [idle_pos, idle_pos], 2, note="open-loop position by CLT, both target-rpm rows")
# Closed-loop idle speed control (Prestige, 1 Dec 2026; user: "we do want closed loop idle though").
# Why: the radiator fan (on the car's own switch, unseen by the ECU) pulls the idle down by 100 to
# 150 rpm, and the valve passes less air hot. The table above stays as the starting point; the
# controller adds or removes valve opening to hold the target speed.
# Target by coolant temperature: the user's figures of 19 Nov (1100 cold is enough, about 900 at
# 60 C, 850 at 75 C), 850 hot. Before: 1360 1360 1300 1200 1160 1100 1060 1000 1000 960 960 940 900
# 900 1000 1100.
# Gains: the valve is worth about 30 to 50 rpm per point here and the speed reading updates once
# per engine cycle, so rusEFI's default (5 points for 100 rpm of error) would overshoot. 1 point
# per 100 rpm at once, plus half a point a second for as long as 100 rpm of error remains; 20 %
# more reaction when the speed is under the target; nothing inside +-25 rpm; authority -8 to +10
# points. Active with the throttle under 3 % and the speed less than 300 rpm over the target.
# The target ramps down over 3 s when coming back to idle. First values: to be judged in a log.
#
# RESULT, 16:03 log (DataLogs/2026-12-01_16.03.11.mlg): it does not work on this firmware. The idle
# controller takes its engine speed from rusEFI's "instant RPM", and the CX 145P1 trigger code never
# fills that in (channel "sync: instant RPM" is 0 in every log). So the controller believes the
# engine stands at 0 rpm: "Idle: coasting" never comes on, even at 2400 rpm with the throttle
# closed, and the correction climbs to its upper limit within 0.65 s of every return to idle
# (at 14.5 %/s = P x target x 1.2, whatever the real speed) and stays there: +10 points, 1300 rpm.
# No setting gets round it ("alwaysInstantRpm" would only spread the zero). It needs the firmware
# to feed instant RPM from the CX trigger, or to give the idle controller the normal RPM.
# Until then: open loop. The targets and gains below stay in the tune, unused.
CLOSED_LOOP_IDLE = False
if not RJ:
    set_const("idleMode", '"Open Loop + Closed Loop"' if CLOSED_LOOP_IDLE else '"Open Loop"',
              note="closed-loop idle speed control" if CLOSED_LOOP_IDLE else "open loop: the idle controller reads 0 rpm on this firmware")
    set_const("cltIdleRpmBins", [-30, -20, -10, 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120], note="coolant C")
    set_const("cltIdleRpm", [1300, 1300, 1250, 1200, 1150, 1100, 1050, 1000, 950, 900, 875, 850, 850, 850, 900, 950], note="target idle speed")
    set_const("idleRpmPid_pFactor", [0.01], 4, note="1 point of valve per 100 rpm")
    set_const("idleRpmPid_iFactor", [0.005], 4, note="half a point a second per 100 rpm")
    set_const("idleRpmPid_dFactor", [0.0], 4, note="")
    set_const("idleRpmPid_minValue", [-8], 0, note="may close the valve by 8 points")
    set_const("idleRpmPid_maxValue", [10], 0, note="may open it by 10")
    set_const("idlerpmpid_iTermMin", [-8], 0, note="")
    set_const("idlerpmpid_iTermMax", [10], 0, note="")
    set_const("pidExtraForLowRpm", [20], 0, note="20 % more reaction under the target")
    set_const("idlePidRpmDeadZone", [25], 0, note="no correction within 25 rpm of the target")
    set_const("idlePidRpmUpperLimit", [300], 0, note="idle = less than 300 rpm over the target")
    set_const("idlePidDeactivationTpsThreshold", [3.0], note="idle = throttle under 3 %")
    set_const("idleReturnTargetRamp", '"no"', note="off: with it on the target starts 300 rpm high at every return to idle")
    set_const("idleReturnTargetRampDuration", [3.0], note="over 3 s")
    # User, 1 Dec: "about 850rpm idle, 950rpm with the ac on (not currently working or wired, but
    # for the future)". The target with the air conditioning on is set now; it does nothing until
    # an A/C request input is wired and assigned (the board offers D10 for it).
    set_const("acIdleRpmTarget", [950], 0, note="idle target with the air conditioning on (not wired yet)")
# 1 Dec 2026, 14:44 log, three start attempts at 63 C with the throttle closed (user: "it fires
# once, but doesn't keep running without throttle"): the engine fires, reaches 820-920 rpm, the
# manifold drops to 28-31 kPa and the speed falls away within a second. The valve stood at 40 %
# while cranking and just after; steady idle needs 44 % at 60 C (39.5 kPa). With the earlier,
# wrong trigger angle the 18 deg of extra advance made enough torque on that air. So: more air
# while cranking and in the first seconds (the firmware blends from this to the running table over
# 200 engine cycles). Before: 60 55 50 45 42 40 40 40.
set_const("cltCrankingCorr", [64.0, 60.0, 57.0, 54.0, 52.0, 50.0, 50.0, 50.0], 2,
          note="cranking position by CLT -40..100 C")

# Ignition: 4x BERU ZSE030 coil-on-plug (VAG short coil, integrated amplifier) on B15/B14/B12/B11 =
# cylinders 1-4. First start as two-wire wasted spark (pairs 1+4, 3+2): a 360 deg trigger-angle
# error cannot stop it. Switch to "Individual Coils" once phase is confirmed (goal: fully sequential).
set_const("ignitionMode", '"Wasted Spark"', note="COP fired in pairs for first start; later Individual Coils")
# Coil outputs are set here, not inherited: CurrentTune.msq holds whatever tune was last opened
# in TunerStudio (13 Nov: the B13/B10 test tune), and every output would silently follow it.
# B13/B10 are the board defaults for cylinders 5 and 6, unused on four cylinders.
# 19 Nov 2026 (user): "B10 coil 1, B11 coil 2, B13 coil 3, B15 coil 4. B12 and B14 are broken."
# Wasted spark pairs are then B10+B15 (coils 1+4) and B13+B11 (coils 3+2).
COIL_PINS = ("B10 Coil 6", "B11 Coil 4", "B13 Coil 5", "B15 Coil 1", "NONE", "NONE")
COIL_NOTE = "coils 1-4 on B10, B11, B13, B15 (wiring of 19 Nov; B12 and B14 broken)"
if RJ:      # standard loom (LOOM_GUIDE.md): the board's own coil outputs 1 to 4
    COIL_PINS = ("B15 Coil 1", "B14 Coil 2", "B12 Coil 3", "B11 Coil 4", "NONE", "NONE")
    COIL_NOTE = "standard loom: coils 1-4 on B15, B14, B12, B11"
for _i, _pin in enumerate(COIL_PINS, 1):
    set_const("ignitionPins%d" % _i, '"%s"' % _pin, note=COIL_NOTE)
# Injector and fuel pump outputs as wired on the car since 19 Nov 2026. User: "inj1 b1, inj2 b2,
# inj3 b3, inj4 b4 ... and we'll change the wiring to match"; pump relay on B17 since 17 Nov.
# Outputs the user found broken, all from the time the coils ran without their power ground:
# B5 on both units, B6 on unit 1 (1B0038). Before: injectors 1-4 on B6, B5, B4, B3 and the pump
# relay on B16. The entries for cylinders 5 and 6 are cleared so no pin is named twice.
INJECTOR_PINS = ("B1 injector output 6", "B2 injector output 5", "B3 injector output 4", "B4 injector output 3", "NONE", "NONE")
INJECTOR_NOTE = "injector N on pin BN (wiring of 19 Nov)"
FUEL_PUMP_PIN = "B17 Low Side output 3 or injector 7 (has flyback D4)"
FUEL_PUMP_NOTE = "pump relay on B17 since 17 Nov"
if RJ:      # standard loom: the board's injector outputs 1 to 4, pump relay on the board's own pin
    INJECTOR_PINS = ("B6 injector output 1", "B5 injector output 2", "B4 injector output 3", "B3 injector output 4", "NONE", "NONE")
    INJECTOR_NOTE = "standard loom: first injector set, cylinders 1-4 on B6, B5, B4, B3"
    FUEL_PUMP_PIN = "B16 Low Side output 4 / Fuel Pump Relay (has flyback D5)"
    FUEL_PUMP_NOTE = "standard loom: pump relay on B16"
for _i, _pin in enumerate(INJECTOR_PINS, 1):
    set_const("injectionPins%d" % _i, '"%s"' % _pin, note=INJECTOR_NOTE)
set_const("fuelPumpPin", '"%s"' % FUEL_PUMP_PIN, note=FUEL_PUMP_NOTE)
if RJ:
    # Everything else the standard loom fixes (LOOM_GUIDE.md section 10). B8 and B9 are the
    # board's fan and main relay outputs; in the standard they carry injectors 7 and 8, so the
    # fan moves to B17 and the main relay output is off (the ignition switch pulls the relay in).
    set_const("fanPin", '"B17 Low Side output 3 or injector 7 (has flyback D4)"', note="standard loom: fan relay on B17 (B8 is injector 7)")
    set_const("mainRelayPin", '"NONE"', note="standard loom: main relay on the ignition switch (B9 is injector 8)")
    set_const("boostControlPin", '"B7 VVT1 or Low Side output 1 (has flyback D2)"', note="standard loom: boost solenoid on B7")
    set_const("isBoostControlEnabled", '"disabled"', note="no boost table yet: the solenoid stays off, the wastegate works on its spring alone")
    # The MAP sensor in this tune is the Prestige's MPX4250, which reads to 250 kPa, so the
    # cut-off has to sit below that to be able to act. The VEMS file cut at 260 kPa.
    set_const("boostCutPressure", [240], 0, note="overboost fuel cut within the range of a 250 kPa MAP sensor (VEMS: 260)")
    # Rev counter: on the car it is fed by the Thomson AEI unit (user, 27 Nov), which goes when the
    # ECU drives the coils. B13 is a 5 V logic output; level and pulses per turn the instrument
    # wants are not known yet. Two per turn is the usual four-cylinder figure.
    set_const("tachOutputPin", '"B13 Coil 5"', note="standard loom: rev counter signal on B13 (5 V logic; interface to the instrument open)")
    set_const("tachPulsePerRev", [2.0], note="starting value: one pulse per spark, two per turn")
    set_const("vehicleName", "CX car 2", note="")
    set_const("engineCode", "M25", note="2.5 L four-cylinder; exact engine type not recorded")
    # Second injector set. The share table is the part of the fuel mass the second set delivers,
    # looked up by rpm and the lambda table's load (MAP). 0 = first set alone.
    STAGE2_PINS = ("B2 injector output 5", "B1 injector output 6", "B8 Fan Relay Weak Low Side output 2 (no flyback here)",
                   "B9 Main Relay Weak Low Side output 1 (no flyback here)")
    for _i in range(1, 13):
        _pin = STAGE2_PINS[_i - 1] if (SECOND_INJ_FLOW and _i <= 4) else "NONE"
        set_const("injectionPinsStage2%d" % _i, '"%s"' % _pin,
                  note="standard loom: second set, cylinders 1-4 on B2, B1, B8, B9" if SECOND_INJ_FLOW else "one injector set: second-stage outputs off")
    set_const("enableStagedInjection", '"enabled"' if SECOND_INJ_FLOW else '"disabled"', note="")
    STAGE_RPM = np.array([1000.0, 2000.0, 3000.0, 4000.0, 5000.0, 6000.0])
    STAGE_KPA = np.array([40.0, 90.0, 110.0, 120.0, 180.0, 280.0])
    stage_share = np.zeros((6, 6))
    if SECOND_INJ_FLOW:
        set_const("injectorSecondary_flow", [SECOND_INJ_FLOW], 2, note="second injector set as rated")
        set_const("secondaryInjectorCompensationMode", '"None"', note="as the first set")
        set_const("injectorSecondary_battLagCorrTable", [np.round(lag_at_dp, 2)] * 2, 2,
                  note="same generic curve as the first set - replace with the injectors' data")
        # The first set alone up to 110 kPa; from 120 kPa (3000 rpm and up) both sets with the same
        # pulse width, which puts second/(first+second) of the fuel through the second set: 75 %
        # for 400 + 1200. A switch rather than a slow blend: a small share would give the big
        # injectors pulses far below 1 ms. At 2000 rpm the first set carries it to 180 kPa, at
        # 1000 rpm everywhere. Checked below against the VE and lambda tables at 40 C charge
        # temperature: the first set alone stays under 60 % duty wherever the table says 0.
        _equal = 5.0 * round(100.0 * SECOND_INJ_FLOW / (NEW_INJ_FLOW + SECOND_INJ_FLOW) / 5.0)
        stage_share[3:, 2:] = _equal        # 120, 180, 280 kPa from 3000 rpm
        stage_share[5, 1] = _equal          # 280 kPa at 2000 rpm
        _mg_per_ms = NEW_INJ_FLOW * RUSEFI_FUEL_DENSITY / 60.0
        stage_duty_first_alone = np.zeros((6, 6))
        for _y, _k in enumerate(STAGE_KPA):
            for _x, _r in enumerate(STAGE_RPM):
                _air = interp2(r_ve, r_ve_rpm, r_ve_kpa, _r, _k) / 100 * _k * (DISP_L / CYL) / (AIR_R * 313.15)
                _mg = _air / (STOICH * vems_lambda(_r, _k)) * 1000
                stage_duty_first_alone[_y, _x] = _mg / _mg_per_ms * _r / 120000.0
        assert stage_duty_first_alone[stage_share == 0].max() < 0.60, stage_duty_first_alone
    set_const("injectorStagingRpmBins", STAGE_RPM, note="")
    set_const("injectorStagingLoadBins", STAGE_KPA, note="MAP, kPa")
    set_const("injectorStagingTable", stage_share, 0, note="share of the fuel through the second set, %")
set_const("twoWireBatchIgnition", '"yes"', note="both COPs of a pair fire")
set_const("sparkDwellValues", [2.5] * 8, 2, note="VAG coil 2.5 ms @14 V (MaxxECU)")
volt_bins = [8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0]
set_const("dwellVoltageCorrValues", [round(14.0 / b / 0.02) * 0.02 for b in volt_bins], 2,
          note="~14/V, bins 8..15 V")
set_const("ignitionDwellForCrankingMs", [3.5], 1, note="was 6 ms; ~2.5 ms x 14/10.5 V")

if RJ:
    msq = re.sub(r'tuneComment="[^"]*"', 'tuneComment="car 2, standard loom, %s. Maps converted from VEMS 250kW n001692 2007.11.08 by vems_to_rusefi.py; trigger, coils and idle valve as on the Untitled Prestige. Never run on this car."'
                 % ("4 x 400 cc + 4 x 1200 cc staged" if SECOND_INJ_FLOW else "4 x 1200 cc"), msq, count=1)
elif "by vems_to_rusefi.py" not in msq:      # CurrentTune.msq may already be a converted tune
    msq = msq.replace('tuneComment="', 'tuneComment="Converted from VEMS Untitled u004347 2007.11.08-22.30.06 by vems_to_rusefi.py - ', 1)
# Target firmware: cx-p1-first-start build (same 1812 constants/offsets as the 2 July build)
msq = re.sub(r'signature="rusEFI [^"]*"', f'signature="{NEW_FW_SIGNATURE}"', msq, count=1)
open(OUT_MSQ, "w", encoding="ISO-8859-1").write(msq)
m1_changes = len(changes)

# P1 variant for logging-only cranks: three sensors, outputs off in the tune.
# Trigger angle = compression TDC #1 in the 720 deg P1 cycle: cam edge at A = 705.4 deg after
# tooth 0 (23 Oct, steady to 0.1 deg; the decoder always puts the cam in the second revolution)
# + 456 = 441.4. Independent check: plugs-out cranking-speed dips put TDC 1/4 at 81 mod 360
# (model range 75-89; tools/tdc_from_cranking.py --pair14). 441 keeps sequential injection and
# later individual coils on the right revolution; wasted spark is the same as 81.
# Strobed 16 Nov on unit 1 (1B0038), fixed 10 deg, engine running, with 441: the flywheel mark
# stood about 9.5 ring teeth (9 to 10; 23.6 deg) before the user's bracket, and the bracket is at
# 10 deg AFTER TDC (user: at TDC the mark is above the bracket; the teeth move down). So it fired
# at about 13.6 deg BTDC: angle = 441 + (13.6 - 10) = 444.6. Teeth counted from a photo
# (strobe_2026-11-16_teeth_count.png), good to about a tooth (2.5 deg): strobe again with 445.
# Strobed again 20 Nov on spare 3 (330038), synced on the stud, 19.0 deg commanded, with 445.
# The marks as the user gave them that day: three painted ring teeth 4 teeth apart, the middle
# (large) one is the TDC tooth and the bracket is its TDC position, so the 16 Nov assumption above
# (bracket 10 deg after TDC) was wrong. The TDC tooth stood 7.5 teeth above the white dot on the
# housing and the dot is 9.5 teeth before the bracket: 17 teeth = 42 deg BTDC at the flash, 23 deg
# before the commanded spark (photos/strobe_2026-11-20_*, strobe_2026-11-20_teeth_count.png).
# Not known yet: whether the light (coil-on-plug, no plug lead) flashes at the spark or when the
# coil starts charging, 14.3 deg earlier at 958 rpm. Spark 23 deg early = 468; 9 deg early = 454.
# User, 20 Nov: 454 first, then strobe again. Done on the fixed-timing tune the same afternoon:
# the clamp is on the coils' +12 V wire and the marks do not move with rpm, so the light fires at
# the spark. The user's clip of that strobe (photos/strobe_2026-11-20_1706_fixed10_angle454.mp4,
# count on strobe_2026-11-20_1706_teeth_count.png) shows the painted teeth and the bracket in one
# frame: the lower 10-degree tooth 3.7 teeth before the bracket, the TDC tooth 7.7 teeth = 19 deg
# BTDC with 10 commanded and 454. Spark 9 deg early: 454 + 9 = 463. (The first reading, through
# the white dot and two photos, had put it at 468; it was two teeth out.)
P1_TRIGGER_ANGLE_BEFORE_STROBE = 441.0
P1_TRIGGER_ANGLE = 463.0
set_const("trigger_type", '"Citroen CX 145P1"', note="ring gear + flywheel stud + cam")
set_const("triggerInputPins2", '"C18 VR1+ Discrete for low count wheel"', note="flywheel stud VR on C18/C19")
# Set the cam explicitly instead of inheriting it from CurrentTune.msq: on 6 Nov a cam-off test
# (VVT mode Inactive) saved there left the 16 Oct firmware with no stud edges and no sync.
set_const("camInputs1", '"C5 CAM 1 / HALL1"', note="cam Hall on C5")
set_const("vvtMode1", '"Single Tooth"', note="one cam pulse per cycle gives the P1 phase")
set_const("isInjectionEnabled", '"disabled"', note="logging crank only - enable after setting the P1 angle")
set_const("isIgnitionEnabled", '"disabled"', note="logging crank only - enable after setting the P1 angle")
set_const("globalTriggerAngleOffset", [P1_TRIGGER_ANGLE], 0, note="445 until 20 Nov; strobed on the stud 20 Nov: with 454 and fixed 10 deg the TDC tooth stood 7.7 teeth (19 deg) before the bracket")
# VR1 (discrete comparator, flywheel stud) threshold is looked up by RPM, and RPM stays 0
# until the stud has been seen: the first bin is what it cranks with. 0.6 V saw nothing on
# 16 Oct (15:32 log); 0.25 V is the cranking test value.
set_const("vrThreshold1_values", [0.25, 0.35, 0.6, 0.8, 1.0, 1.2], 2, note="VR1 stud: low threshold at cranking")
open(OUT_MSQ_P1, "w", encoding="ISO-8859-1").write(msq)
p1_changes = len(changes)

# P1 strobe crank: find the stud -> TDC angle with a timing light, independent of the cam (its
# bolt was moved on 23 Oct, so the 228 deg cam-edge measurement may no longer hold). Spark on,
# fuel off, fixed 10 deg (fixed mode also applies while cranking). Start angle from the cranking
# speed dips (tools/tdc_from_cranking.py). 16 Oct, all plugs in: TDC 61-100 deg after tooth 0,
# mod 180. 23 Oct 13:27 and 13:31, plugs 2+3 out: a single dip per revolution, TDC 1/4 at 81 deg
# (model range 75-89) in both cranks, so 1/4 vs 2/3 is settled. New angle = old + (reading - 10).
set_const("isIgnitionEnabled", '"enabled"', note="strobe crank: spark only")
set_const("timingMode", '"fixed"', note="fixedTiming during cranking too")
open(OUT_MSQ_P1_STROBE, "w", encoding="ISO-8859-1").write(msq)
strobe_changes = len(changes)

# P1 first start on the cranking-speed estimate, before any strobe: fuel on, fixed 10 deg, same
# angle as above. True advance = 10 + TDC - 81: 10 deg BTDC if the estimate is right, 2-18 over
# the model range, 10 deg ATDC if the July/228 calibration (~61) were right. If it doesn't fire,
# try 71 then 61; kickback means raise the angle (P1_TEST_PLAN.md).
set_const("isInjectionEnabled", '"enabled"', note="first start at the estimated angle")
open(OUT_MSQ_P1_START, "w", encoding="ISO-8859-1").write(msq)

# Copies in the TunerStudio project folder, next to CX_2026-10-28_as_it_ran.msq, named after the
# firmware build (date and branch from the signature) and the coil wiring they are made for:
# CX_<date>_<branch>_<coils 1 and 4 on>_<kind>.msq
import shutil
_fw = re.search(r"rusEFI (?:cx-p1-)?(\S+?)\.(\d{4})\.(\d{2})\.(\d{2})\.", NEW_FW_SIGNATURE)
TUNE_PREFIX = ("CX_CAR2_" if RJ else "CX_") + "%s-%s-%s_%s_%s_" % (_fw.group(2), _fw.group(3), _fw.group(4), _fw.group(1), WIRING_TAG)
PROJECT_COPIES = []
for _src, _kind in ((OUT_MSQ_P1, "logcrank_no_spark_no_fuel"), (OUT_MSQ_P1_STROBE, "strobe_spark_only")):
    _dst = os.path.join(TUNE_DIR, TUNE_PREFIX + _kind + ".msq")
    shutil.copyfile(_src, _dst)
    PROJECT_COPIES.append(os.path.normpath(_dst))

# Test tunes for the ECU reboots at the spark of coils 1+4 (13 Nov crash reports: every hard fault
# 18-19 us after "coils 1+4 off"). Each is the first-start tune plus the edits listed.
def _variant(kind, edits, prefix="10degree_fixed_timing_TEST_"):
    global msq
    _keep, _n = msq, len(changes)
    for _name, _value in edits:
        set_const(_name, _value, 2 if _name == "fixedTiming" else None)
    _dst = os.path.join(TUNE_DIR, TUNE_PREFIX + prefix + kind + ".msq")
    open(_dst, "w", encoding="ISO-8859-1").write(msq)
    msq = _keep
    del changes[_n:]
    PROJECT_COPIES.append(os.path.normpath(_dst))


# Running tune (16 Nov, after the strobe; user: "bring back the dynamic ignition table"): the
# first-start tune with timing from the ignition table (the VEMS table, 19-20 deg at idle, 39.5 max)
# instead of the fixed 10 deg. Nothing else differs. IAT retard (0 to -3 deg above 30 C) applies.
# Names since 19 Nov (user): "10degree_fixed_timing" (was "firststart") for strobing and
# "normal_running" (was "running_ignition_table") for everything else.
# The strobe tune runs with the cam input off (user, 19 Nov: "so it won't start without vr1"):
# with camInputs1 = NONE the cam pin is not enabled and the decoder runs on ring + stud only, so
# there is no cam backup and no sync without the stud (VR1, C18/C19), and the strobe can only be
# read against the stud. Wasted spark as before; fuel becomes batch (every injector every
# revolution, half pulse); warning P0341 "cam missing". vvtMode1 = Inactive alone does NOT take the
# cam out (firmware session, 16 Nov). Needs isPhaseSyncRequiredForIgnition = no (every tune here).
_variant("10degree_fixed_timing", [("camInputs1", '"NONE"')], prefix="")
_variant("normal_running", [("timingMode", '"dynamic"')], prefix="")
if not RJ:
    # 1 Dec 2026 (user: "We also still need a .teeth log file for the maintainer"): the running
    # tune with the SD card writing trigger logs instead of normal logs, for a run with the laptop
    # connected (TunerStudio then keeps the normal log, lambda included). Binary, 8 bytes an
    # edge: the CSV logs of 16 Nov (55 bytes an edge) lost 65 to 89 % of the time to the card.
    # Not yet checked on this firmware that the binary log is free of gaps: simulator test first.
    _variant("normal_running_SD_teeth_log", [("timingMode", '"dynamic"'), ("sdTriggerLog", '"Trigger"'),
                                             ("sdTriggerLogCsv", '"Binary"')], prefix="")
    # Bench only (user, 1 Dec: run the max-rpm simulation on one of the damaged units): the
    # running tune with the rev limit out of the way, for the firmware's own trigger simulator
    # on a unit powered from USB alone. Never for a unit in a car.
    _variant("BENCH_ONLY_max_rpm_simulation_rev_limit_12000", [("timingMode", '"dynamic"'), ("rpmHardLimit", [12000])], prefix="")
# 17-19 Nov: the wiring variants of the running tune (coil 3 on B11 or B15, pump relay on B17,
# injector 2 on B2, injectors 1 and 2 on B1 and B2) are gone: the pump and injector pins are in the
# base above, and the coil 3 test was withdrawn. Their files were moved to superseded_tunes/.

# Individual coils: coil 1 and coil 4 fire 360 deg apart instead of together, so the next crash
# report names one of them. Needs the phase, which is settled (441/445, not 81; outputs 1 = flywheel side).
# Until the cam has given the phase the firmware falls back to wasted spark by itself.
if not RJ:
    _variant("individual_coils", [("ignitionMode", '"Individual Coils"')])
# Spark position between ring-tooth edges. 145 teeth is odd, so the two coil pairs (180 deg = 72.5
# teeth apart) sit half a tooth apart relative to the teeth. With trigger angle 81/441 and fixed
# 10 deg the spark is 71.0 deg after tooth 0 = 28.597 teeth: pair 1+4 fires at 0.597 of a tooth
# pitch after a rising edge, pair 3+2 at 0.097. The ring signal's falling edge is at 0.551
# (re_24.teeth, 2298 teeth, 0.545-0.557), so every 1+4 spark comes 0.046 tooth behind a falling
# edge (35 us at 540 rpm, 10 us at 1870 rpm) and no 3+2 spark is ever near an edge.
#  - 10.86 deg: pair 1+4 at 0.25, pair 3+2 at 0.75 - both pairs well clear of both edges.
#  - 11.24 deg: half a tooth further - pair 3+2 at 0.597, pair 1+4 at 0.097. If the reboots are a
#    firmware timing clash they move to coils 3+2; if they are coil 1/4 hardware they stay.
# Both stay on the angle they were worked out for (441, as run until 16 Nov): with 445 the plain
# first-start tune already has pair 1+4 at 0.208 and pair 3+2 at 0.708, clear of the falling edge.
if not RJ:
    _variant("timing_10.86_clear_of_tooth_edges", [("fixedTiming", [10.86]),
                                                   ("globalTriggerAngleOffset", [P1_TRIGGER_ANGLE_BEFORE_STROBE])])
    _variant("timing_11.24_moves_clash_to_coils_3_2", [("fixedTiming", [11.24]),
                                                       ("globalTriggerAngleOffset", [P1_TRIGGER_ANGLE_BEFORE_STROBE])])
# (The cam-off test tune of 16 Nov is now the 10degree_fixed_timing tune itself.)

# The original ECU on the 16 Oct firmware has its own TunerStudio project. Its tune is the 28 Oct
# as-it-ran file plus the idle-air and fuel trims above and, since 13 Nov, the P1 trigger angle
# (it ran with 81: same wasted spark, sequential injection one revolution off), and the coil
# outputs for the wiring above. The angle is in the file name; the 441 file is left as it is.
OLD_FW_PROJECT = os.path.join(HERE, "..", "..", "CX_Prestige_Untitled_fw_2026-10-16")
OLD_FW_BASE = os.path.join(OLD_FW_PROJECT, "CX_2026-10-28_as_it_ran.msq")
OLD_FW_OUT = os.path.join(OLD_FW_PROJECT, "CX_2026-11-13_as_it_ran_more_idle_air_leaner_%d_%s.msq" % (P1_TRIGGER_ANGLE, WIRING_TAG))


def _body(text, name):
    return re.search(r'(<constant\b[^>]*\bname="%s"[^>]*>)(.*?)(</constant>)' % re.escape(name), text, re.S)


OLD_FW_WRITTEN = None
WRITE_OLD_FW_TUNE = False        # original ECU (290037) is dead since 16 Nov; its tunes stay as they are
if WRITE_OLD_FW_TUNE and os.path.exists(OLD_FW_BASE):
    _old = open(OLD_FW_BASE, encoding="ISO-8859-1").read()
    for _n in ("veRpmBins", "veLoadBins", "cltIdleCorrBins"):       # same axes, or the tables don't transfer
        assert np.allclose(np.array(_body(_old, _n).group(2).split(), float),
                           np.array(_body(msq, _n).group(2).split(), float)), _n
    _was = np.array(_body(_old, "veTable").group(2).split(), float)
    _now = np.array(_body(msq, "veTable").group(2).split(), float)
    assert np.allclose(_was * FUEL_TRIM, _now, atol=0.11), "as-it-ran VE is not this converter's VE"
    for _n in ["veTable", "cltIdleCorrTable", "globalTriggerAngleOffset"] + ["ignitionPins%d" % _i for _i in range(1, 7)]:
        _m = _body(_old, _n)
        _old = _old[:_m.start(2)] + _body(msq, _n).group(2) + _old[_m.end(2):]
    open(OLD_FW_OUT, "w", encoding="ISO-8859-1").write(_old)
    OLD_FW_WRITTEN = os.path.normpath(OLD_FW_OUT)

# --- report ---------------------------------------------------------------------
if __name__ == "__main__":
    np.set_printoptions(linewidth=200, suppress=True)
    print(f"source: {SRC_CFG}\n{hdr.get('SerialNumber')} fw {hdr.get('Version')}")
    print(f"req_fuel={req_fuel} ms  crank_ve={crank_ve}%  old inj={OLD_INJ_FLOW} new inj={NEW_INJ_FLOW} cc/min  K={K:.4f}")
    print("VEMS (old injector) lag ms @", {b: float(l) for b, l in zip(lag_bins, lag)})
    print(f"cranking @20C: VEMS PW={pw20:.2f} ms -> {base20:.1f} mg/cyl/cycle")
    for t in cbins:
        mg, pw = vems_crank_mg(t, iat=min(t, 20.0))
        print(f"  CLT {t:5.0f}: VEMS PW {pw:6.2f} ms = {mg:6.1f} mg   coef {mg / base20:.2f}   new-inj PW {mg / 1000 / (NEW_INJ_FLOW * RUSEFI_FUEL_DENSITY / 60000):5.2f} ms + lag")
    print("after-start factor rows (CLT -20..80) x engine cycles", pc_rev); print(np.round(pcf, 2))
    print("injector lag ms (both rows):", list(np.round(lag_at_dp, 2)))
    print("\nVE rusEFI (rows kPa bottom->top, cols rpm):\n      " + " ".join(f"{r:5.0f}" for r in r_ve_rpm))
    for k, row in zip(r_ve_kpa, r_ve):
        print(f"{k:5.0f} " + " ".join(f"{x:5.1f}" for x in row))
    print(f"\nchanged constants ({m1_changes} in {os.path.basename(OUT_MSQ)}, then P1, strobe and first-start extras):")
    for i, c in enumerate(changes):
        if i in (m1_changes, p1_changes, strobe_changes):
            print("  " + "-" * 40)
        print(f"  {c[0]:32s} {c[3]}")
    print("\nwrote", OUT_MSQ, "\nwrote", OUT_MSQ_P1, "\nwrote", OUT_MSQ_P1_STROBE, "\nwrote", OUT_MSQ_P1_START)
