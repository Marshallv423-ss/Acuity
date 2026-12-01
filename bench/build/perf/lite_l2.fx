/*
    Acuity | Local detail restoration for ReShade
    Install after anti-aliasing, upscaling and tone mapping, before optional grain.
    License: MIT
*/

#ifndef ACUITY_FAST
    #define ACUITY_FAST 0 // 0 HQ (21-texel estimator), 1 Fast (13-texel), 2 Lite (5-texel kernel, lowest cost)
#endif
#ifndef ACUITY_TEMPORAL
    #define ACUITY_TEMPORAL 0 // 1 enables correction history
#endif
#ifndef ACUITY_COMPUTE
    #define ACUITY_COMPUTE 0 // 1 forces the shared-memory compute path for spatial mode (temporal mode always uses it)
#endif
#ifndef BUFFER_COLOR_SPACE
    #define BUFFER_COLOR_SPACE 1
#endif

#define _ACUITY_CAN_COMPUTE ((__RENDERER__ >= 0xb000 && __RENDERER__ < 0x10000) || __RENDERER__ >= 0x14300)
#define _ACUITY_LITE (ACUITY_FAST == 2)
#define _ACUITY_SPARSE (ACUITY_FAST == 1)
#define _ACUITY_HISTORY (ACUITY_TEMPORAL && _ACUITY_CAN_COMPUTE && !_ACUITY_LITE)
#define _ACUITY_CS (_ACUITY_CAN_COMPUTE && !_ACUITY_LITE && (ACUITY_COMPUTE || ACUITY_TEMPORAL))
#define _ACUITY_EPS 1e-4
#define _ACUITY_LAST_PIXEL int2(BUFFER_WIDTH - 1, BUFFER_HEIGHT - 1)

uniform int Preset <
    ui_type = "combo";
    ui_label = "Preset";
    ui_items = "Custom\0Mild softness\0Heavy softness\0Upscaled (67-77%)\0Upscaled (50-58%)\0Noisy image\0";
    ui_tooltip = "Custom uses the sliders below.";
> = 0;

uniform float Strength <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 3.0; ui_step = 0.01;
    ui_label = "Restoration strength";
    ui_tooltip = "Scales the correction. Zero returns the source image.";
> = 0.80;

uniform float Stability <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 1.0; ui_step = 0.01;
    ui_label = "Fine-pattern protection";
    ui_tooltip = "Reduces gain on pixel-scale curvature, including grain and some aliasing.";
> = 0.73;

uniform float GrainThreshold <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 0.10; ui_step = 0.001;
    ui_label = "Grain protection";
    ui_tooltip = "Raise slightly for visible grain or stochastic rendering noise.";
> = 0.0;

uniform float Overshoot <
    ui_type = "slider";
    ui_category = "Advanced";
    ui_category_closed = true;
    ui_min = 0.0; ui_max = 0.2; ui_step = 0.005;
    ui_label = "Extra contrast allowance";
    ui_tooltip = "Adds to the local range limit, as a fraction of neighborhood contrast.";
> = 0.0;

uniform float OvershootFloor <
    ui_type = "slider";
    ui_category = "Advanced";
    ui_min = 0.0; ui_max = 0.05; ui_step = 0.001;
    ui_label = "Extra minimum allowance";
    ui_tooltip = "Adds an absolute margin to both ends of the local range.";
> = 0.0;

uniform int DebugView <
    ui_type = "combo";
    ui_category = "Advanced";
    ui_items = "Off\0Correction\0Restoration confidence\0";
    ui_label = "Debug view";
> = 0;

#if _ACUITY_HISTORY
uniform float TemporalStability <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 1.0; ui_step = 0.01;
    ui_label = "Temporal stabilization";
    ui_tooltip = "Averages recent corrections when the source neighborhood matches.";
> = 0.65;
uniform uint AcuityFrame < source = "framecount"; >;
uniform float AcuityFrameMS < source = "frametime"; >;
#endif

texture AcuityBackBufferTex : COLOR;
sampler AcuityBackBuffer
{
    Texture = AcuityBackBufferTex;
    MinFilter = POINT; MagFilter = POINT; MipFilter = POINT;
    AddressU = CLAMP; AddressV = CLAMP;
};

// Fits from benchmark spatial cycle 3. The branches use different confidence supports.
#if _ACUITY_SPARSE
    #define _ACUITY_CROSS 2.820149
    #define _ACUITY_DIAGONAL 0.791350
    #define _ACUITY_OUTER -0.546891
    #define _ACUITY_FREQ 0.186700
    #define _ACUITY_BASE 0.349638
    #define _ACUITY_RATIO 0.240263
    #define _ACUITY_TRANSITION 0.396613
    #define _ACUITY_MARGIN 0.021262
    #define _ACUITY_PEAK 0.761288
    #define _ACUITY_GRAIN 0.001248
#else
    #define _ACUITY_CROSS 3.070841
    #define _ACUITY_DIAGONAL 0.654235
    #define _ACUITY_OUTER -0.555077
    #define _ACUITY_FREQ 0.159068
    #define _ACUITY_BASE 0.297029
    #define _ACUITY_RATIO 0.225806
    #define _ACUITY_TRANSITION 0.304537
    #define _ACUITY_MARGIN 0.006757
    #define _ACUITY_PEAK 1.091284
    #define _ACUITY_GRAIN 0.0
#endif
// Rise of the centre above both neighbours, as a fraction of local contrast, that fully opens the peak allowance.
#define _ACUITY_PEAK_GATE 0.3

float4 AcuitySettings()
{
    float4 settings = Preset <= 0 ? float4(Strength, Stability, GrainThreshold, Overshoot) :
                      Preset == 1 ? float4(0.55, 0.62, 0.0, 0.0) :
                      Preset == 2 ? float4(1.85, 0.82, 0.0, 0.0) :
                      Preset == 3 ? float4(0.90, 0.73, 0.0, 0.025) :
                      Preset == 4 ? float4(1.45, 0.73, 0.0, 0.012) :
                                    float4(0.80, 0.62, 0.0, 0.0);
    return clamp(settings, 0.0, float4(3.0, 1.0, 0.1, 0.2));
}

float AcuityMinimum()
{
    return Preset == 0 ? clamp(OvershootFloor, 0.0, 0.05) : 0.0;
}

// The settings are uniform over the frame, so the vertex shader resolves them once and the pixel
// shader receives them as constant inputs instead of re-evaluating presets for every pixel.
void AcuityVS(uint id : SV_VertexID, out float4 pos : SV_Position, out float2 uv : TEXCOORD0,
              out nointerpolation float4 settings : TEXCOORD1, out nointerpolation float minimum : TEXCOORD2)
{
    uv = float2(id == 2 ? 2.0 : 0.0, id == 1 ? 2.0 : 0.0);
    pos = float4(uv * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0);
    settings = AcuitySettings();
    minimum = AcuityMinimum();
}

float3 AcuityFinite(float3 color)
{
#if BUFFER_COLOR_SPACE == 2
    #if __RENDERER__ >= 0xa000
        // Test the exponent bits because hardware fast math can fold float predicates.
        bool3 valid = (asuint(color) & 0x7f800000u) != 0x7f800000u;
        color = float3(valid.r ? color.r : 0.0, valid.g ? color.g : 0.0, valid.b ? color.b : 0.0);
    #endif
    return clamp(color, -65504.0, 65504.0);
#else
    return saturate(color);
#endif
}

float AcuityLuma(float3 color)
{
#if BUFFER_COLOR_SPACE == 2
    float rootY = sqrt(max(dot(AcuityFinite(color), float3(0.2126, 0.7152, 0.0722)), 0.0));
    return rootY / (1.0 + rootY);
#elif BUFFER_COLOR_SPACE == 3 || BUFFER_COLOR_SPACE == 4
    return dot(saturate(color), float3(0.2627, 0.6780, 0.0593));
#else
    return dot(saturate(color), float3(0.2126, 0.7152, 0.0722));
#endif
}

// The HQ slope-overlap cue is a ratio, so it uses a cheaper channel than luma: green for SDR and
// HDR10 code values (equivalent on validation), perceptual luma for linear scRGB.
float AcuityCue(float3 color)
{
#if BUFFER_COLOR_SPACE == 2
    return AcuityLuma(color);
#else
    return saturate(color.g);
#endif
}

#define _ACUITY_FETCH(X, Y) tex2Dfetch(AcuityBackBuffer, clamp(pix + int2(X, Y), int2(0, 0), _ACUITY_LAST_PIXEL)).rgb
#define _ACUITY_SAMPLE(X, Y) AcuityLuma(_ACUITY_FETCH(X, Y))

// Fast estimator: x is the overlap of successive same-signed slopes, y their total variation.
float2 AcuityEvidence(float left, float c, float right)
{
    float a = c - left;
    float b = right - c;
    return float2(max(0.0, abs(a + b) - abs(a - b)), abs(a) + abs(b));
}

// HQ estimator term: half the overlap, min(|a|, |b|) for same-signed slopes, and the total variation.
float2 AcuityOverlap(float left, float c, float right)
{
    float a = c - left;
    float b = right - c;
    return float2(a * b > 0.0 ? min(abs(a), abs(b)) : 0.0, abs(a) + abs(b));
}

struct AcuityProbe
{
    float center;
    float4 cross;
    float contrast;
    float confidence;
    float upper;
    float lower;
    float delta;
};

#if !_ACUITY_LITE
// Correction from the 13-texel luma neighbourhood and the slope-overlap ratio.
AcuityProbe AcuityResolve(float c, float n, float s, float w, float e, float nw, float ne, float sw, float se,
                          float nn, float ss, float ww, float ee, float ratio, float signal, float4 settings, float minimum)
{
    AcuityProbe probe;
    probe.center = c;
    probe.cross = float4(n, s, w, e);
    probe.confidence = saturate((ratio - _ACUITY_RATIO) / _ACUITY_TRANSITION);

    float low = min(min(c, min(min(n, s), min(w, e))), min(min(nw, ne), min(sw, se)));
    float high = max(max(c, max(max(n, s), max(w, e))), max(max(nw, ne), max(sw, se)));
    probe.contrast = high - low;
    float near = 0.25 * (((c - w) + (c - e)) + ((c - n) + (c - s)));
    float diag = 0.25 * (((c - nw) + (c - ne)) + ((c - sw) + (c - se)));
    float far = 0.25 * (((c - ww) + (c - ee)) + ((c - nn) + (c - ss)));
    float nyquist = saturate(abs(near) / ((_ACUITY_EPS + probe.contrast) * _ACUITY_FREQ));
    float gain = settings.x * (1.0 - settings.y * nyquist) * lerp(_ACUITY_BASE, 1.0, probe.confidence);
    float support = 1.0;
#if _ACUITY_SPARSE
    support = (signal * signal) / (signal * signal + _ACUITY_GRAIN * _ACUITY_GRAIN + 1e-8);
#endif
    [branch] if (settings.z > 0.0)
    {
        float edge = (abs(e - w) + abs(s - n)) * 0.25;
        float threshold = settings.z;
        support *= edge * edge / (edge * edge + threshold * threshold);
    }

    float detail = _ACUITY_CROSS * near + _ACUITY_DIAGONAL * diag + _ACUITY_OUTER * far;
    float amount = gain * support * detail;
    float extra = (_ACUITY_MARGIN + settings.w) * probe.contrast;
    extra += minimum;
    // The soft-peak allowance restores thin lines and dots, so it opens only where the centre rises
    // above (or dips below) both neighbours along an axis or diagonal. Edge shoulders never do, so
    // edges stay free of halos.
    float peakUp = max(max(c - max(w, e), c - max(n, s)), max(c - max(nw, se), c - max(ne, sw)));
    float peakDown = max(max(min(w, e) - c, min(n, s) - c), max(min(nw, se) - c, min(ne, sw) - c));
    float peakScale = 1.0 / (_ACUITY_PEAK_GATE * probe.contrast + _ACUITY_EPS);
    float peakAllowance = _ACUITY_PEAK * probe.confidence * support * abs(far);
    probe.upper = (high - c) + extra + peakAllowance * saturate(peakUp * peakScale) + _ACUITY_EPS;
    probe.lower = (c - low) + extra + peakAllowance * saturate(peakDown * peakScale) + _ACUITY_EPS;
    float normalized = amount / (amount >= 0.0 ? probe.upper : probe.lower);
    normalized *= normalized;
    probe.delta = amount * rsqrt(sqrt(1.0 + normalized * normalized));
    return probe;
}

// Pixel-shader analysis, used for Fast mode and renderers without compute shaders.
AcuityProbe AcuityAnalyze(int2 pix, float3 color, float4 settings, float minimum)
{
    float c = AcuityLuma(color);
    float3 rn = _ACUITY_FETCH(0, -1), rs = _ACUITY_FETCH(0, 1), rw = _ACUITY_FETCH(-1, 0), re = _ACUITY_FETCH(1, 0);
    float3 rnw = _ACUITY_FETCH(-1, -1), rne = _ACUITY_FETCH(1, -1), rsw = _ACUITY_FETCH(-1, 1), rse = _ACUITY_FETCH(1, 1);
    float3 rnn = _ACUITY_FETCH(0, -2), rss = _ACUITY_FETCH(0, 2), rww = _ACUITY_FETCH(-2, 0), ree = _ACUITY_FETCH(2, 0);
    float n = AcuityLuma(rn), s = AcuityLuma(rs), w = AcuityLuma(rw), e = AcuityLuma(re);
    float nw = AcuityLuma(rnw), ne = AcuityLuma(rne), sw = AcuityLuma(rsw), se = AcuityLuma(rse);
    float nn = AcuityLuma(rnn), ss = AcuityLuma(rss), ww = AcuityLuma(rww), ee = AcuityLuma(ree);
#if _ACUITY_SPARSE
    float2 evidence = AcuityEvidence(nw, n, ne) + AcuityEvidence(w, c, e) + AcuityEvidence(sw, s, se);
    evidence += AcuityEvidence(nw, w, sw) + AcuityEvidence(n, c, s) + AcuityEvidence(ne, e, se);
    evidence += AcuityEvidence(ww, w, c) + AcuityEvidence(c, e, ee);
    evidence += AcuityEvidence(nn, n, c) + AcuityEvidence(c, s, ss);
    float ratio = evidence.x / (evidence.y + _ACUITY_EPS);
    float signal = 0.05 * evidence.x;
#else
    float qc = AcuityCue(color), qn = AcuityCue(rn), qs = AcuityCue(rs), qw = AcuityCue(rw), qe = AcuityCue(re);
    float qnw = AcuityCue(rnw), qne = AcuityCue(rne), qsw = AcuityCue(rsw), qse = AcuityCue(rse);
    float qnn = AcuityCue(rnn), qss = AcuityCue(rss), qww = AcuityCue(rww), qee = AcuityCue(ree);
    float qwwn = AcuityCue(_ACUITY_FETCH(-2, -1)), qeen = AcuityCue(_ACUITY_FETCH(2, -1));
    float qwws = AcuityCue(_ACUITY_FETCH(-2, 1)), qees = AcuityCue(_ACUITY_FETCH(2, 1));
    float qnnw = AcuityCue(_ACUITY_FETCH(-1, -2)), qssw = AcuityCue(_ACUITY_FETCH(-1, 2));
    float qnne = AcuityCue(_ACUITY_FETCH(1, -2)), qsse = AcuityCue(_ACUITY_FETCH(1, 2));
    // The 18 triplets are the horizontal and vertical triplets centred on each texel of the 3x3 block.
    float2 evidence = AcuityOverlap(qnw, qn, qne) + AcuityOverlap(qw, qc, qe) + AcuityOverlap(qsw, qs, qse);
    evidence += AcuityOverlap(qnw, qw, qsw) + AcuityOverlap(qn, qc, qs) + AcuityOverlap(qne, qe, qse);
    evidence += AcuityOverlap(qww, qw, qc) + AcuityOverlap(qc, qe, qee);
    evidence += AcuityOverlap(qnn, qn, qc) + AcuityOverlap(qc, qs, qss);
    evidence += AcuityOverlap(qwwn, qnw, qn) + AcuityOverlap(qn, qne, qeen);
    evidence += AcuityOverlap(qwws, qsw, qs) + AcuityOverlap(qs, qse, qees);
    evidence += AcuityOverlap(qnnw, qnw, qw) + AcuityOverlap(qw, qsw, qssw);
    evidence += AcuityOverlap(qnne, qne, qe) + AcuityOverlap(qe, qse, qsse);
    float ratio = 2.0 * evidence.x / (evidence.y + 9.0 * _ACUITY_EPS);
    float signal = 0.0;
#endif
    return AcuityResolve(c, n, s, w, e, nw, ne, sw, se, nn, ss, ww, ee, ratio, signal, settings, minimum);
}

#endif

#if _ACUITY_LITE
// Lite: a 5-texel Laplacian with Nyquist protection and a smooth limit to the local range.
// It has no slope estimator, so it costs about as much as the cheapest common sharpeners.
// The shared sliders map onto its own scale: default strength 0.80 -> 0.75, protection 0.73 -> 0.90.
#define _ACUITY_LITE_GAIN 3.75     // 4 x 0.9375: kernel weight times the strength mapping
#define _ACUITY_LITE_FREQ (1.0 / 0.22)
#define _ACUITY_LITE_MARGIN 0.015

float AcuityLiteDelta(int2 pix, float c, float4 settings, float minimum)
{
    float n = _ACUITY_SAMPLE(0, -1), s = _ACUITY_SAMPLE(0, 1), w = _ACUITY_SAMPLE(-1, 0), e = _ACUITY_SAMPLE(1, 0);
    float lap = c - 0.25 * ((n + s) + (w + e));
    float low = min(min(min(n, s), min(w, e)), c);
    float high = max(max(max(n, s), max(w, e)), c);
    float range = high - low;
    float nyquist = saturate(abs(lap) / (range + _ACUITY_EPS) * _ACUITY_LITE_FREQ);
    float gain = _ACUITY_LITE_GAIN * settings.x * (1.0 - saturate(settings.y + 0.17) * nyquist);
    [branch] if (settings.z > 0.0)
    {
        float edge = (abs(e - w) + abs(s - n)) * 0.25;
        gain *= edge * edge / (edge * edge + settings.z * settings.z);
    }
    float delta = gain * lap;
    float extra = (_ACUITY_LITE_MARGIN + settings.w) * range;
    extra += minimum;
    float limit = (delta > 0.0 ? high - c : c - low) + extra + _ACUITY_EPS;
    float t = delta / limit;
    t *= t;
    return delta * rsqrt(sqrt(1.0 + t * t));
}
#endif

// Chroma is compressed along its original direction only as needed to fit the gamut.
float3 AcuitySetLuma(float3 color, float y, float target)
{
    float high = max(color.r, max(color.g, color.b));
    float low = min(color.r, min(color.g, color.b));
    float white = (1.0 - target) / max(high - y, 1e-7);
    float black = target / max(y - low, 1e-7);
    if (black < min(white, 1.0))
        return saturate(black * (color - low));
    if (white < 1.0)
        return saturate(1.0 - white * (high - color));
    return saturate(color + (target - y));
}

#if BUFFER_COLOR_SPACE == 3
float3 AcuityDecode(float3 x)
{
    float3 p = pow(saturate(x), 1.0 / 78.84375);
    return pow(max(p - 0.8359375, 0.0) / max(18.8515625 - 18.6875 * p, 1e-6), 1.0 / 0.1593017578125);
}
float3 AcuityEncode(float3 light)
{
    float3 p = pow(saturate(light), 0.1593017578125);
    return pow((0.8359375 + 18.8515625 * p) / (1.0 + 18.6875 * p), 78.84375);
}
#elif BUFFER_COLOR_SPACE == 4
float3 AcuityDecode(float3 x)
{
    x = saturate(x);
    return x <= 0.5 ? x * x / 3.0 : (exp((x - 0.55991073) / 0.17883277) + 0.28466892) / 12.0;
}
float3 AcuityEncode(float3 light)
{
    light = saturate(light);
    return light <= 1.0 / 12.0 ? sqrt(3.0 * light) :
        0.17883277 * log(max(12.0 * light - 0.28466892, 1e-6)) + 0.55991073;
}
#endif

float4 AcuityApply(float4 color, float c, float delta, float confidence)
{
    if (DebugView > 0)
    {
        float value = DebugView == 1 ? saturate(0.5 + 4.0 * delta) : confidence;
        return float4(value, value, value, color.a);
    }
    color.rgb = AcuityFinite(color.rgb);
    if (abs(delta) < 1e-8)
        return color;
#if BUFFER_COLOR_SPACE == 2
    float target = clamp(c + delta, 0.0, 0.996105);
    float oldRoot = c / max(1.0 - c, 0.003895);
    float newRoot = target / (1.0 - target);
    float shift = (newRoot - oldRoot) * (newRoot + oldRoot);
    float limit = 0.6 * (oldRoot * oldRoot) + 0.018;
    shift = clamp(shift, -limit, limit);
    color.rgb = clamp(color.rgb + shift, -65504.0, 65504.0);
#elif BUFFER_COLOR_SPACE == 3 || BUFFER_COLOR_SPACE == 4
    float3 light = AcuityDecode(color.rgb);
    float y = dot(light, float3(0.2627, 0.6780, 0.0593));
    float perceptual = AcuityEncode(float3(y, y, y)).x;
    float code = saturate(perceptual + delta);
    float target = AcuityDecode(float3(code, code, code)).x;
    // A single gain preserves linear chromaticity and keeps zero channels at zero.
    float peak = max(light.r, max(light.g, light.b));
    float gain = min(clamp(target / max(y, 1e-7), 0.60, 1.60), 1.0 / max(peak, 1e-7));
    color.rgb = saturate(AcuityEncode(light * gain));
#elif _ACUITY_LITE
    color.rgb = saturate(color.rgb + delta);
#else
    color.rgb = AcuitySetLuma(color.rgb, c, saturate(c + delta));
#endif
    return color;
}

#if !_ACUITY_CS
float4 AcuityPS(float4 position : SV_Position, float2 uv : TEXCOORD0,
               nointerpolation float4 settings : TEXCOORD1, nointerpolation float minimum : TEXCOORD2) : SV_Target
{
    int2 pix = int2(position.xy);
    float4 color = tex2Dfetch(AcuityBackBuffer, pix);
#if _ACUITY_LITE
    float c = AcuityLuma(color.rgb);
    float delta = AcuityLiteDelta(pix, c, settings, minimum);
    [branch] if (DebugView > 0)
        return AcuityApply(color, c, delta, 1.0);
    #if BUFFER_COLOR_SPACE <= 1
        return float4(saturate(saturate(color.rgb) + delta), color.a);
    #else
        return AcuityApply(color, c, delta, 1.0);
    #endif
#else
    AcuityProbe probe = AcuityAnalyze(pix, color.rgb, settings, minimum);
    return AcuityApply(color, probe.center, probe.delta, probe.confidence);
#endif
}
#else
// Compute path. Each 16x16 group loads its 20x20 neighbourhood once into shared memory, converts it
// to luma and cue once per texel, computes the horizontal and vertical slope terms once per texel,
// and box-sums them, which reproduces the 18-triplet HQ estimator exactly at a fraction of the work.
#define _ACUITY_GROUP 16
#define _ACUITY_APRON 2
#define _ACUITY_SPAN 20
#define _ACUITY_INNER 18
#define _ACUITY_GROUPS_X ((BUFFER_WIDTH + _ACUITY_GROUP - 1) / _ACUITY_GROUP)
#define _ACUITY_GROUPS_Y ((BUFFER_HEIGHT + _ACUITY_GROUP - 1) / _ACUITY_GROUP)

texture AcuityHistory0 { Width = BUFFER_WIDTH; Height = BUFFER_HEIGHT; Format = R32U; };
storage2D<uint> AcuityHistoryWrite0 { Texture = AcuityHistory0; };
sampler2D<uint> AcuityHistoryRead0 { Texture = AcuityHistory0; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; };
#if _ACUITY_HISTORY
texture AcuityHistory1 { Width = BUFFER_WIDTH; Height = BUFFER_HEIGHT; Format = R32U; };
texture AcuityTileTags { Width = _ACUITY_GROUPS_X; Height = _ACUITY_GROUPS_Y; Format = R32U; };
storage2D<uint> AcuityHistoryWrite1 { Texture = AcuityHistory1; };
storage2D<uint> AcuityTagWrite { Texture = AcuityTileTags; };
sampler2D<uint> AcuityHistoryRead1 { Texture = AcuityHistory1; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; };
groupshared uint AcuityPreviousTag;
#endif

groupshared float AcuityTileLuma[_ACUITY_SPAN * _ACUITY_SPAN];
groupshared float AcuityTileCue[_ACUITY_SPAN * _ACUITY_SPAN];
groupshared float2 AcuityTileSlope[_ACUITY_INNER * _ACUITY_INNER];

#if _ACUITY_HISTORY
uint AcuitySettingsTag(float4 settings)
{
    uint tag = 283985047u;
    tag = (tag ^ asuint(settings.x)) * 16777619u;
    tag = (tag ^ asuint(settings.y)) * 16777619u;
    tag = (tag ^ asuint(settings.z)) * 16777619u;
    tag = (tag ^ asuint(settings.w)) * 16777619u;
    tag = (tag ^ asuint(OvershootFloor)) * 16777619u;
    tag = (tag ^ asuint(TemporalStability)) * 16777619u;
    return (tag ^ uint(DebugView)) * 16777619u;
}

uint AcuityFrameTag(uint frame, uint key)
{
    return (frame * 2654435761u) ^ key;
}

uint AcuityLoadHistory(int2 pix, bool even)
{
    pix = clamp(pix, int2(0, 0), _ACUITY_LAST_PIXEL);
    // Only read the prior texture. All workgroups write the other texture this frame.
    [branch] if (even)
        return tex2Dfetch(AcuityHistoryWrite1, pix);
    return tex2Dfetch(AcuityHistoryWrite0, pix);
}

float AcuityLoadLuma(int2 pix, bool even)
{
    return f16tof32(AcuityLoadHistory(pix, even) & 65535u);
}
#endif

void AcuityCS(uint3 dispatchID : SV_DispatchThreadID, uint3 groupID : SV_GroupID, uint3 threadID : SV_GroupThreadID, uint groupIndex : SV_GroupIndex)
{
    float4 settings = AcuitySettings();
#if _ACUITY_HISTORY
    uint key = AcuitySettingsTag(settings);
    uint tag = AcuityFrameTag(AcuityFrame, key);
    if (groupIndex == 0)
    {
        AcuityPreviousTag = tex2Dfetch(AcuityTagWrite, int2(groupID.xy));
        tex2Dstore(AcuityTagWrite, int2(groupID.xy), tag);
    }
#endif
    int2 origin = int2(groupID.xy) * _ACUITY_GROUP - _ACUITY_APRON;
    for (int i = int(groupIndex); i < _ACUITY_SPAN * _ACUITY_SPAN; i += _ACUITY_GROUP * _ACUITY_GROUP)
    {
        int2 pix = clamp(origin + int2(i % _ACUITY_SPAN, i / _ACUITY_SPAN), int2(0, 0), _ACUITY_LAST_PIXEL);
        float3 rgb = tex2Dfetch(AcuityBackBuffer, pix).rgb;
        AcuityTileLuma[i] = AcuityLuma(rgb);
        AcuityTileCue[i] = AcuityCue(rgb);
    }
    barrier();
#if _ACUITY_SPARSE
    // The sparse estimator reads its ten triplets directly from shared luma.
#else
    for (int j = int(groupIndex); j < _ACUITY_INNER * _ACUITY_INNER; j += _ACUITY_GROUP * _ACUITY_GROUP)
    {
        int k = (j / _ACUITY_INNER + 1) * _ACUITY_SPAN + (j % _ACUITY_INNER + 1);
        float q = AcuityTileCue[k];
        AcuityTileSlope[j] = AcuityOverlap(AcuityTileCue[k - 1], q, AcuityTileCue[k + 1]) +
                             AcuityOverlap(AcuityTileCue[k - _ACUITY_SPAN], q, AcuityTileCue[k + _ACUITY_SPAN]);
    }
    barrier();
#endif

    int2 pix = int2(dispatchID.xy);
    if (pix.x > _ACUITY_LAST_PIXEL.x || pix.y > _ACUITY_LAST_PIXEL.y)
        return;
    int k = (int(threadID.y) + _ACUITY_APRON) * _ACUITY_SPAN + int(threadID.x) + _ACUITY_APRON;
    float c = AcuityTileLuma[k];
    float n = AcuityTileLuma[k - _ACUITY_SPAN], s = AcuityTileLuma[k + _ACUITY_SPAN];
    float w = AcuityTileLuma[k - 1], e = AcuityTileLuma[k + 1];
    float nw = AcuityTileLuma[k - _ACUITY_SPAN - 1], ne = AcuityTileLuma[k - _ACUITY_SPAN + 1];
    float sw = AcuityTileLuma[k + _ACUITY_SPAN - 1], se = AcuityTileLuma[k + _ACUITY_SPAN + 1];
    float nn = AcuityTileLuma[k - 2 * _ACUITY_SPAN], ss = AcuityTileLuma[k + 2 * _ACUITY_SPAN];
    float ww = AcuityTileLuma[k - 2], ee = AcuityTileLuma[k + 2];
#if _ACUITY_SPARSE
    float2 evidence = AcuityEvidence(nw, n, ne) + AcuityEvidence(w, c, e) + AcuityEvidence(sw, s, se);
    evidence += AcuityEvidence(nw, w, sw) + AcuityEvidence(n, c, s) + AcuityEvidence(ne, e, se);
    evidence += AcuityEvidence(ww, w, c) + AcuityEvidence(c, e, ee);
    evidence += AcuityEvidence(nn, n, c) + AcuityEvidence(c, s, ss);
    float ratio = evidence.x / (evidence.y + _ACUITY_EPS);
    float signal = 0.05 * evidence.x;
#else
    int o = (int(threadID.y) + 1) * _ACUITY_INNER + int(threadID.x) + 1;
    float2 evidence = (AcuityTileSlope[o - _ACUITY_INNER - 1] + AcuityTileSlope[o - _ACUITY_INNER] + AcuityTileSlope[o - _ACUITY_INNER + 1]) +
                      (AcuityTileSlope[o - 1] + AcuityTileSlope[o] + AcuityTileSlope[o + 1]) +
                      (AcuityTileSlope[o + _ACUITY_INNER - 1] + AcuityTileSlope[o + _ACUITY_INNER] + AcuityTileSlope[o + _ACUITY_INNER + 1]);
    float ratio = 2.0 * evidence.x / (evidence.y + 9.0 * _ACUITY_EPS);
    float signal = 0.0;
#endif
    AcuityProbe probe = AcuityResolve(c, n, s, w, e, nw, ne, sw, se, nn, ss, ww, ee, ratio, signal, settings, AcuityMinimum());
    float delta = probe.delta;

#if _ACUITY_HISTORY
    bool even = (AcuityFrame & 1u) == 0u;
    uint expected = AcuityFrameTag(AcuityFrame - 1u, key);
    [branch] if (TemporalStability > 0.0 && settings.x > 0.0 && DebugView < 2 &&
                 AcuityPreviousTag != 0u && AcuityPreviousTag == expected)
    {
        uint word = AcuityLoadHistory(pix, even);
        float change = abs(probe.center - f16tof32(word & 65535u));
        float4 previous = float4(AcuityLoadLuma(pix + int2(0, -1), even), AcuityLoadLuma(pix + int2(0, 1), even),
                                 AcuityLoadLuma(pix + int2(-1, 0), even), AcuityLoadLuma(pix + int2(1, 0), even));
        float4 difference = abs(previous - probe.cross);
        change = max(change, max(max(difference.x, difference.y), max(difference.z, difference.w)));
        float tolerance = min(0.002 + 0.35 * probe.contrast, 0.07);
        float match = saturate(1.0 - change / tolerance);
        float halfLife = 70.77 * saturate(TemporalStability) * match;
        float weight = exp2(-clamp(AcuityFrameMS, 1.0, 160.0) / max(halfLife, 1e-3));
        float radius = min(0.0015 + 0.16 * probe.contrast, 0.032);
        float history = f16tof32(word >> 16u);
        if (abs(history) <= 1.0)
            delta = clamp(delta + weight * clamp(history - delta, -radius, radius), -probe.lower, probe.upper);
    }
#endif
    float value = DebugView == 2 ? probe.confidence : delta;
    uint state = (f32tof16(value) << 16u) | f32tof16(probe.center);
#if _ACUITY_HISTORY
    [branch] if (even)
        tex2Dstore(AcuityHistoryWrite0, pix, state);
    else
        tex2Dstore(AcuityHistoryWrite1, pix, state);
#else
    tex2Dstore(AcuityHistoryWrite0, pix, state);
#endif
}

float4 AcuityApplyPS(float4 position : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    int2 pix = int2(position.xy);
    uint state;
#if _ACUITY_HISTORY
    [branch] if ((AcuityFrame & 1u) == 0u)
        state = tex2Dfetch(AcuityHistoryRead0, pix);
    else
        state = tex2Dfetch(AcuityHistoryRead1, pix);
#else
    state = tex2Dfetch(AcuityHistoryRead0, pix);
#endif
    float value = f16tof32(state >> 16u);
    float4 color = tex2Dfetch(AcuityBackBuffer, pix);
    return AcuityApply(color, AcuityLuma(color.rgb), value, value);
}
#endif

technique Acuity <
    ui_label = "Acuity Sharpen";
    ui_tooltip = "Local detail restoration. Place after anti-aliasing and upscaling.";
>
{
#if _ACUITY_CS
    pass Restore
    {
        ComputeShader = AcuityCS<_ACUITY_GROUP, _ACUITY_GROUP>;
        DispatchSizeX = _ACUITY_GROUPS_X;
        DispatchSizeY = _ACUITY_GROUPS_Y;
    }
    pass Apply
    {
        VertexShader = AcuityVS;
        PixelShader = AcuityApplyPS;
    }
#else
    pass Restore
    {
        VertexShader = AcuityVS;
        PixelShader = AcuityPS;
    }
#endif
}
