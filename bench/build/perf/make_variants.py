"""Build timing variants of the optimized HQ analysis from the current Acuity.fx."""
from pathlib import Path

HERE = Path(__file__).parent
src = (HERE.parents[2] / "Acuity.fx").read_text(encoding="utf-8")
block = (HERE / "hq_block.txt").read_text(encoding="utf-8")

start = src.index("    float c = AcuityLuma(color);\n    float n = _ACUITY_SAMPLE(0, -1)")
end = src.index("    probe.confidence = saturate((ratio - _ACUITY_RATIO) / _ACUITY_TRANSITION);")
helpers = '''#define _ACUITY_FETCH(X, Y) tex2Dfetch(AcuityBackBuffer, clamp(pix + int2(X, Y), int2(0, 0), _ACUITY_LAST_PIXEL)).rgb

// Cheap channel for the slope-overlap cue.
float AcuityCue(float3 color)
{
#if BUFFER_COLOR_SPACE == 2
    return AcuityLuma(color);
#else
    return saturate(color.g);
#endif
}

// Half the slope overlap (min of two same-signed slopes) and the total variation of one triplet.
float2 AcuityOverlap(float left, float c, float right)
{
    float a = c - left;
    float b = right - c;
    return float2(a * b > 0.0 ? min(abs(a), abs(b)) : 0.0, abs(a) + abs(b));
}

'''
opt = src[:start] + block + src[end:]
opt = opt.replace("struct AcuityProbe\n", helpers + "struct AcuityProbe\n", 1)
assert "AcuityOverlap(float left" in opt
(HERE / "opt_evidence.fx").write_text(opt, encoding="utf-8")

gate_old = '''    float extra = (_ACUITY_MARGIN + settings.w) * probe.contrast +
                  _ACUITY_PEAK * probe.confidence * support * abs(far);
    if (Preset == 0)
        extra += clamp(OvershootFloor, 0.0, 0.05);
    probe.upper = (high - c) + extra + _ACUITY_EPS;
    probe.lower = (c - low) + extra + _ACUITY_EPS;'''
gate_new = '''    float extra = (_ACUITY_MARGIN + settings.w) * probe.contrast;
    if (Preset == 0)
        extra += clamp(OvershootFloor, 0.0, 0.05);
    // The soft-peak allowance restores thin lines and dots, so it applies only where the centre rises
    // above (or dips below) both neighbours along an axis or diagonal. Edge shoulders never do.
    float peakUp = max(max(c - max(w, e), c - max(n, s)), max(c - max(nw, se), c - max(ne, sw)));
    float peakDown = max(max(min(w, e) - c, min(n, s) - c), max(min(nw, se) - c, min(ne, sw) - c));
    float peakScale = 1.0 / (_ACUITY_PEAK_GATE * probe.contrast + _ACUITY_EPS);
    float peakAllowance = _ACUITY_PEAK * probe.confidence * support * abs(far);
    probe.upper = (high - c) + extra + peakAllowance * saturate(peakUp * peakScale) + _ACUITY_EPS;
    probe.lower = (c - low) + extra + peakAllowance * saturate(peakDown * peakScale) + _ACUITY_EPS;'''
assert gate_old in src
for name, text in (("gate.fx", src), ("opt_gate.fx", opt)):
    t = text.replace(gate_old, gate_new).replace("#define _ACUITY_EPS 1e-4", "#define _ACUITY_EPS 1e-4\n#define _ACUITY_PEAK_GATE 0.3")
    (HERE / name).write_text(t, encoding="utf-8")
print("variants written")
