import re
import subprocess
from pathlib import Path

PROJ_DIR = Path("/home/user/Projects/ESP32-HDMI32")
SIM_DIR = PROJ_DIR / "output" / "sim"
REPORT_PATH = PROJ_DIR / "output" / "spice_simulation_report.txt"


def run_ngspice(cir_path: Path) -> str:
    res = subprocess.run(
        ["ngspice", "-b", str(cir_path)],
        check=True,
        text=True,
        capture_output=True,
    )
    return res.stdout + "\n" + res.stderr


def parse_meas(output: str, name: str) -> float:
    m = re.search(rf"^\s*{re.escape(name)}\s*=\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)", output, re.M)
    if not m:
        raise RuntimeError(f"Could not parse ngspice measurement '{name}' from output:\n{output}")
    return float(m.group(1))


def simulate_rgb_dac() -> dict:
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    results = {}

    # 1. Steady-state DC levels across all 4 binary states for R_gpio = 0 Ohm and R_gpio = 25 Ohm
    for r_gpio in (0.0, 25.0):
        levels = {}
        r_eff_gpio = max(r_gpio, 1e-6)
        for msb in (0, 1):
            for lsb in (0, 1):
                code = f"{msb}{lsb}"
                v_msb = 3.3 * msb
                v_lsb = 3.3 * lsb
                cir = SIM_DIR / f"rgb_dc_r{int(r_gpio)}_{code}.cir"
                cir.write_text(f"""* ESP32-HDMI32 RGB 2-bit DAC DC check (R_gpio={r_gpio} Ohm, state={code})
Vmsb n_msb_drv 0 DC {v_msb}
Vlsb n_lsb_drv 0 DC {v_lsb}
Rg_m n_msb_drv n_msb {r_eff_gpio}
Rg_l n_lsb_drv n_lsb {r_eff_gpio}
R20 n_msb v_sum 390
R21 n_lsb v_sum 820
R22 v_sum 0 75
.op
.control
run
print v(v_sum)
quit
.endc
.end
""")
                out = run_ngspice(cir)
                m = re.search(r"v\(v_sum\)\s*=\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)", out)
                if not m:
                    raise RuntimeError(f"Failed to parse v(v_sum) for {code}:\n{out}")
                levels[code] = float(m.group(1))

        assert levels["00"] < levels["01"] < levels["10"] < levels["11"], f"Non-monotonic levels: {levels}"
        vpp = levels["11"] - levels["00"]
        assert 0.65 <= vpp <= 0.76, f"RGB DAC Vpp out of VGA tolerance: {vpp:.4f} V"
        results[f"dc_rgpio_{int(r_gpio)}"] = levels

    # 2. Transient VGA line-rate sweep (00 -> 01 -> 10 -> 11) through C25=100nF into MS9288C input
    tran_cir = SIM_DIR / "rgb_dac_tran.cir"
    tran_cir.write_text("""* ESP32-HDMI32 RGB 2-bit DAC Transient AC-Coupling Check (31.5 kHz VGA scanline)
* Steps through 00, 01, 10, 11 with realistic ESP32 GPIO output resistance (~25 Ohm)
Vlsb n_lsb_drv 0 PULSE(0 3.3 0 10n 10n 8u 16u)
Vmsb n_msb_drv 0 PULSE(0 3.3 0 10n 10n 16u 32u)
Rg_l n_lsb_drv n_lsb 25
Rg_m n_msb_drv n_msb 25
R20 n_msb v_sum 390
R21 n_lsb v_sum 820
R22 v_sum 0 75
C25 v_sum dac_rin 100n
R_ms9288c dac_rin 0 100k
.tran 50n 320u 256u
.control
run
meas tran vpp_sum PP v(v_sum) from=256u to=320u
meas tran vpp_ac_out PP v(dac_rin) from=256u to=320u
meas tran vmin_ac_out MIN v(dac_rin) from=256u to=320u
meas tran vmax_ac_out MAX v(dac_rin) from=256u to=320u
quit
.endc
.end
""")
    tran_out = run_ngspice(tran_cir)
    vpp_sum = parse_meas(tran_out, "vpp_sum")
    vpp_ac = parse_meas(tran_out, "vpp_ac_out")
    vmin_ac = parse_meas(tran_out, "vmin_ac_out")
    vmax_ac = parse_meas(tran_out, "vmax_ac_out")
    assert 0.65 <= vpp_ac <= 0.75, f"AC-coupled RGB Vpp out of range: {vpp_ac:.4f} V"
    assert abs(vpp_ac - vpp_sum) < 0.02, f"Excessive AC attenuation across C25: sum={vpp_sum}, out={vpp_ac}"
    results["tran"] = {
        "vpp_sum": vpp_sum,
        "vpp_ac_out": vpp_ac,
        "vmin_ac_out": vmin_ac,
        "vmax_ac_out": vmax_ac,
    }
    return results


def simulate_audio_filter() -> dict:
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    audio_cir = SIM_DIR / "audio_filter_ac.cir"
    audio_cir.write_text("""* ESP32-HDMI32 Audio RC Low-Pass & Stereo AC Coupling Filter
* AUDIO_OUT -> R31 (1k) -> C28 (10nF to GND) -> C29 (1uF -> AUD_ALIN) & C30 (1uF -> AUD_ARIN)
Vin audio_out 0 DC 0 AC 1
R31 audio_out v_filt 1k
C28 v_filt 0 10n
C29 v_filt aud_alin 1u
C30 v_filt aud_arin 1u
R_alin aud_alin 0 20k
R_arin aud_arin 0 20k
.ac dec 100 1 1Meg
.control
run
meas ac gain_1k_db find vdb(aud_alin) at=1000
meas ac gain_1k_mag find vm(aud_alin) at=1000
meas ac gain_20k_db find vdb(aud_alin) at=20000
meas ac gain_100k_db find vdb(aud_alin) at=100000
meas ac gain_300k_db find vdb(aud_alin) at=300000
let target_db = gain_1k_db - 3.0103
meas ac f_hp_hz when vdb(aud_alin)=target_db rise=1
meas ac f_lp_hz when vdb(aud_alin)=target_db fall=1
meas ac ch_diff_max MAX vmag_diff from=20 to=20k
quit
.endc
.end
""")
    # Compute channel balance cleanly without undefined vector vmag_diff
    audio_cir.write_text("""* ESP32-HDMI32 Audio RC Low-Pass & Stereo AC Coupling Filter
* AUDIO_OUT -> R31 (1k) -> C28 (10nF to GND) -> C29 (1uF -> AUD_ALIN) & C30 (1uF -> AUD_ARIN)
Vin audio_out 0 DC 0 AC 1
R31 audio_out v_filt 1k
C28 v_filt 0 10n
C29 v_filt aud_alin 1u
C30 v_filt aud_arin 1u
R_alin aud_alin 0 20k
R_arin aud_arin 0 20k
.ac dec 100 1 1Meg
.control
run
meas ac gain_1k_db find vdb(aud_alin) at=1000
meas ac gain_1k_mag find vm(aud_alin) at=1000
meas ac gain_arin_1k_mag find vm(aud_arin) at=1000
meas ac gain_20k_db find vdb(aud_alin) at=20000
meas ac gain_100k_db find vdb(aud_alin) at=100000
meas ac gain_300k_db find vdb(aud_alin) at=300000
let target_db = gain_1k_db - 3.0103
meas ac f_hp_hz when vdb(aud_alin)=target_db rise=1
meas ac f_lp_hz when vdb(aud_alin)=target_db fall=1
quit
.endc
.end
""")
    out = run_ngspice(audio_cir)
    res = {
        "gain_1k_db": parse_meas(out, "gain_1k_db"),
        "gain_1k_mag": parse_meas(out, "gain_1k_mag"),
        "gain_arin_1k_mag": parse_meas(out, "gain_arin_1k_mag"),
        "gain_20k_db": parse_meas(out, "gain_20k_db"),
        "gain_100k_db": parse_meas(out, "gain_100k_db"),
        "gain_300k_db": parse_meas(out, "gain_300k_db"),
        "f_hp_hz": parse_meas(out, "f_hp_hz"),
        "f_lp_hz": parse_meas(out, "f_lp_hz"),
    }
    assert res["f_hp_hz"] < 20.0, f"Audio high-pass cutoff too high: {res['f_hp_hz']:.2f} Hz"
    assert 12000.0 <= res["f_lp_hz"] <= 20000.0, f"Audio low-pass cutoff unexpected: {res['f_lp_hz']:.1f} Hz"
    assert res["gain_100k_db"] < -14.0, f"Insufficient carrier attenuation at 100 kHz: {res['gain_100k_db']:.2f} dB"
    assert abs(res["gain_1k_mag"] - res["gain_arin_1k_mag"]) < 1e-6
    return res


def main() -> None:
    rgb = simulate_rgb_dac()
    aud = simulate_audio_filter()

    lines = [
        "=== ESP32-HDMI32 ngspice Analog Verification Report ===",
        "",
        "1) RGB 2-bit R-2R DAC (R20=390R, R21=820R, R22=75R, C25=100nF, VDD=3.3V)",
        "   - Ideal GPIO (R_gpio = 0 Ohm):",
        f"       00 -> {rgb['dc_rgpio_0']['00']:.4f} V",
        f"       01 -> {rgb['dc_rgpio_0']['01']:.4f} V",
        f"       10 -> {rgb['dc_rgpio_0']['10']:.4f} V",
        f"       11 -> {rgb['dc_rgpio_0']['11']:.4f} V  (Vpp = {rgb['dc_rgpio_0']['11']:.4f} V)",
        "   - Realistic ESP32 GPIO (R_gpio = 25 Ohm):",
        f"       00 -> {rgb['dc_rgpio_25']['00']:.4f} V",
        f"       01 -> {rgb['dc_rgpio_25']['01']:.4f} V",
        f"       10 -> {rgb['dc_rgpio_25']['10']:.4f} V",
        f"       11 -> {rgb['dc_rgpio_25']['11']:.4f} V  (Vpp = {rgb['dc_rgpio_25']['11']:.4f} V)",
        "   - Transient AC-coupled check @ 31.5 kHz through C25=100nF into 100k load:",
        f"       Pre-cap Vpp (v_sum)      = {rgb['tran']['vpp_sum']:.4f} Vpp",
        f"       Post-cap Vpp (dac_rin)   = {rgb['tran']['vpp_ac_out']:.4f} Vpp (range {rgb['tran']['vmin_ac_out']:+.4f} V .. {rgb['tran']['vmax_ac_out']:+.4f} V)",
        "",
        "2) Audio RC Low-Pass & Stereo AC-Coupling Filter (R31=1k, C28=10nF, C29=C30=1uF, 20k loads)",
        f"   - Passband gain @ 1 kHz       = {aud['gain_1k_db']:.3f} dB ({aud['gain_1k_mag']:.4f} V/V, L/R matched)",
        f"   - Lower -3 dB cutoff (HPF)    = {aud['f_hp_hz']:.2f} Hz (< 20 Hz)",
        f"   - Upper -3 dB cutoff (LPF)    = {aud['f_lp_hz']:.1f} Hz",
        f"   - Response @ 20 kHz           = {aud['gain_20k_db']:.2f} dB",
        f"   - Rejection @ 100 kHz         = {aud['gain_100k_db']:.2f} dB",
        f"   - Rejection @ 300 kHz         = {aud['gain_300k_db']:.2f} dB",
        "",
        "ALL ANALOG SIMULATIONS PASSED!",
    ]
    report = "\n".join(lines) + "\n"
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
