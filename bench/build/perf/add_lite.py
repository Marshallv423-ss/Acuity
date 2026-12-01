"""Add the Lite tier (ACUITY_FAST=2) to Acuity.fx."""
from pathlib import Path

p = Path(__file__).resolve().parents[3] / "Acuity.fx"
s = p.read_text(encoding="utf-8")


def sub(old, new, count=1):
    global s
    assert s.count(old) >= count, old[:80]
    s = s.replace(old, new) if count == "all" else s.replace(old, new, count)


sub("    #define ACUITY_FAST 0 // 1 uses the sparse estimator",
    "    #define ACUITY_FAST 0 // 0 HQ (21-texel estimator), 1 Fast (13-texel), 2 Lite (9-texel kernel, lowest cost)")
sub("#define _ACUITY_HISTORY (ACUITY_TEMPORAL && _ACUITY_CAN_COMPUTE)\n#define _ACUITY_CS (_ACUITY_CAN_COMPUTE && (ACUITY_COMPUTE || ACUITY_TEMPORAL))",
    "#define _ACUITY_LITE (ACUITY_FAST == 2)\n"
    "#define _ACUITY_SPARSE (ACUITY_FAST == 1)\n"
    "#define _ACUITY_HISTORY (ACUITY_TEMPORAL && _ACUITY_CAN_COMPUTE && !_ACUITY_LITE)\n"
    "#define _ACUITY_CS (_ACUITY_CAN_COMPUTE && !_ACUITY_LITE && (ACUITY_COMPUTE || ACUITY_TEMPORAL))")
# Every former Fast-mode conditional now selects the sparse estimator only.
s = s.replace("#if ACUITY_FAST\n", "#if _ACUITY_SPARSE\n")

lite = '''
#if _ACUITY_LITE
// Lite: the original 9-texel Acuity kernel with Nyquist protection and a smooth limit to the local
// range. It has no slope estimator, so it costs about as much as the cheapest common sharpeners.
// The shared sliders map onto its own scale: default strength 0.80 -> 0.45, protection 0.73 -> 0.90.
#define _ACUITY_LITE_CENTER 4.17
#define _ACUITY_LITE_CROSS 0.75
#define _ACUITY_LITE_DIAGONAL 0.2925
#define _ACUITY_LITE_FREQ (1.0 / 0.22)
#define _ACUITY_LITE_MARGIN 0.015

float AcuityLiteDelta(int2 pix, float c, float4 settings)
{
    float n = _ACUITY_SAMPLE(0, -1), s = _ACUITY_SAMPLE(0, 1), w = _ACUITY_SAMPLE(-1, 0), e = _ACUITY_SAMPLE(1, 0);
    float nw = _ACUITY_SAMPLE(-1, -1), ne = _ACUITY_SAMPLE(1, -1), sw = _ACUITY_SAMPLE(-1, 1), se = _ACUITY_SAMPLE(1, 1);
    float sumCross = (n + s) + (w + e);
    float sumDiag = (nw + ne) + (sw + se);
    float low = min(min(min(min(n, s), min(w, e)), min(min(nw, ne), min(sw, se))), c);
    float high = max(max(max(max(n, s), max(w, e)), max(max(nw, ne), max(sw, se))), c);
    float range = high - low;
    float nyquist = saturate(abs(c - 0.25 * sumCross) / (range + _ACUITY_EPS) * _ACUITY_LITE_FREQ);
    float gain = 0.5625 * settings.x * (1.0 - saturate(settings.y + 0.17) * nyquist);
    [branch] if (settings.z > 0.0)
    {
        float edge = (abs(e - w) + abs(s - n)) * 0.25;
        gain *= edge * edge / (edge * edge + settings.z * settings.z);
    }
    float delta = gain * (_ACUITY_LITE_CENTER * c - _ACUITY_LITE_CROSS * sumCross - _ACUITY_LITE_DIAGONAL * sumDiag);
    float extra = (_ACUITY_LITE_MARGIN + settings.w) * range;
    if (Preset == 0)
        extra += clamp(OvershootFloor, 0.0, 0.05);
    float limit = (delta > 0.0 ? high - c : c - low) + extra + _ACUITY_EPS;
    float t = delta / limit;
    t *= t;
    return delta * rsqrt(sqrt(1.0 + t * t));
}
#endif
'''
sub("// Chroma is compressed along its original direction only as needed to fit the gamut.", lite.lstrip("\n") + "\n// Chroma is compressed along its original direction only as needed to fit the gamut.")

sub('''    float4 color = tex2Dfetch(AcuityBackBuffer, pix);
    AcuityProbe probe = AcuityAnalyze(pix, color.rgb, AcuitySettings());
    return AcuityApply(color, probe.center, probe.delta, probe.confidence);''',
    '''    float4 color = tex2Dfetch(AcuityBackBuffer, pix);
#if _ACUITY_LITE
    float c = AcuityLuma(color.rgb);
    return AcuityApply(color, c, AcuityLiteDelta(pix, c, AcuitySettings()), 1.0);
#else
    AcuityProbe probe = AcuityAnalyze(pix, color.rgb, AcuitySettings());
    return AcuityApply(color, probe.center, probe.delta, probe.confidence);
#endif''')

# The HQ/Fast estimator and resolve are not needed by Lite; keep them compiled out there.
sub("// Correction from the 13-texel luma neighbourhood and the slope-overlap ratio.",
    "#if !_ACUITY_LITE\n// Correction from the 13-texel luma neighbourhood and the slope-overlap ratio.")
sub("#if _ACUITY_LITE\n// Lite: the original", "#endif\n\n#if _ACUITY_LITE\n// Lite: the original", 1)
p.write_text(s, encoding="utf-8")
print("Lite added")
