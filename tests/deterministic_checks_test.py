#!/usr/bin/env python3
"""Pure unit tests for deterministic unit-dimension and chemistry balancing checks."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-local-unit-test")
sys.path.insert(0, str(ROOT))
import main  # noqa: E402

checks = []


def check(name, cond, detail=None):
    checks.append((name, bool(cond)))
    if not cond:
        raise AssertionError(f"{name}: {detail}")


def unit_status(question, answer):
    r = main._unit_verify_answer(question, answer)
    return r and r.get("status")


def chem_status(question, answer):
    r = main._chem_verify_answer(question, answer)
    return r and r.get("status")


# --- 单位量纲 ---
check("volume ok", unit_status(
    "一个长方体的长、宽、高分别是 5 cm、4 cm、3 cm，求它的体积。",
    "$60\\ \\text{cm}^3$") == "ok")
check("volume wrong unit", unit_status(
    "一个长方体的长、宽、高分别是 5 cm、4 cm、3 cm，求它的体积。",
    "$60\\ \\text{cm}$") == "mismatch")
check("force from '多大的力'", unit_status(
    "质量 $m=2\\ \\text{kg}$ 的物体受到多大的力才能产生 $3\\ \\text{m/s}^2$ 的加速度？",
    "6 N") == "ok")
check("force wrong unit", unit_status(
    "质量 $m=2\\ \\text{kg}$ 的物体受到多大的力才能产生 $3\\ \\text{m/s}^2$ 的加速度？",
    "6 m/s^2") == "mismatch")
check("power after 做功 does not bind to 功", unit_status(
    "物体在 5 s 内做功 50 J，功率是多少？", "10 W") == "ok")
check("power wrong unit", unit_status(
    "物体在 5 s 内做功 50 J，功率是多少？", "10 J") == "mismatch")
check("speed ok", unit_status("求物体的速度。", "5 m/s") == "ok")
check("speed wrong unit", unit_status("求物体的速度。", "5 kg") == "mismatch")
check("mass percent ok", unit_status(
    "将 20 g 蔗糖完全溶于 80 g 水中，所得溶液的溶质质量分数是多少？",
    "$20\\%$") == "ok")
check("mass percent wrong unit", unit_status(
    "将 20 g 蔗糖完全溶于 80 g 水中，所得溶液的溶质质量分数是多少？",
    "20 N") == "mismatch")
check("density latex unit", unit_status(
    "求物体的密度。", "$2.7\\ \\mathrm{g/cm}^3$") == "ok")
check("molar mass ok", unit_status("硫酸的摩尔质量是多少？", "98 g/mol") == "ok")
check("molar concentration ok", unit_status(
    "稀释后 NaCl 的物质的量浓度是多少？", "1 mol/L") == "ok")
check("heat capacity not misread", unit_status(
    "求该物质的比热容。", "$4200\\ \\text{J/(kg·℃)}$") == "ok")
check("unitless/unknown skipped", unit_status("解方程：$2x+5=13$。", "x=4") is None)
check("no unit in answer skipped", unit_status("求物体的速度。", "5") is None)
check("quantity in given clause not target", unit_status(
    "求质量为 4 kg、速度为 3 m/s 的物体动能。", "18 J") == "ok")
check("correct unit among explanation", unit_status(
    "物体受到的重力是多少？", "质量 3 kg，重力 29.4 N") == "ok")

# --- 化学方程式配平 / 元素守恒 ---
check("methane balanced", chem_status(
    "配平化学方程式：$\\text{CH}_4+\\text{O}_2 \\rightarrow \\text{CO}_2+\\text{H}_2O$。",
    "$\\text{CH}_4+2\\text{O}_2\\xrightarrow{\\text{点燃}}\\text{CO}_2+2\\text{H}_2\\text{O}$") == "ok")
check("methane unbalanced", chem_status(
    "配平化学方程式：$\\text{CH}_4+\\text{O}_2 \\rightarrow \\text{CO}_2+\\text{H}_2O$。",
    "$\\text{CH}_4+\\text{O}_2\\xlongequal{点燃}\\text{CO}_2+\\text{H}_2O$") == "mismatch")
check("xlongequal balanced", chem_status(
    "配平：CH4+O2→CO2+H2O", "CH4+2O2=CO2+2H2O") == "ok")
check("iron displacement balanced", chem_status(
    "写出铁与硫酸铜溶液反应的化学方程式。", "Fe+CuSO4=FeSO4+Cu") == "ok")
check("iron displacement unbalanced", chem_status(
    "写出铁与硫酸铜溶液反应的化学方程式。", "Fe+CuSO4=FeSO4+CuO") == "mismatch")
check("parentheses formula balanced", chem_status(
    "配平：_Ca(OH)2+_H3PO4→_Ca3(PO4)2+_H2O",
    "3Ca(OH)2+2H3PO4=Ca3(PO4)2+6H2O") == "ok")
check("parentheses formula unbalanced", chem_status(
    "配平：_Ca(OH)2+_H3PO4→_Ca3(PO4)2+_H2O",
    "Ca(OH)2+H3PO4=Ca3(PO4)2+H2O") == "mismatch")
check("fraction coefficient supported", chem_status(
    "配平：C+O2→CO", "2C+O2=2CO") == "ok")
check("non-trigger question skipped", chem_status(
    "下列关于化学方程式的说法正确的是？", "CH4+O2=CO2+H2O") is None)
check("no equation skipped", chem_status(
    "写出铁与硫酸铜溶液反应的化学方程式。", "铁把铜置换出来") is None)
check("ionic equation skipped", chem_status(
    "写出氢氧化钠与盐酸反应的离子方程式。", "OH^-+H^+=H2O") is None)
check("precipitate/gas arrows stripped", chem_status(
    "写出碳酸钙与盐酸反应的化学方程式。", "CaCO3+2HCl=CaCl2+H2O+CO2↑") == "ok")

print(f"PASS deterministic checks test ({len(checks)} checks)")
