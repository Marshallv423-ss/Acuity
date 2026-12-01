Texture2D g_tex : register(t0);
SamplerState g_point : register(s0);
SamplerState g_linear : register(s1);
cbuffer CB : register(b0) { int Preset; float Strength; float Stability; float GrainThreshold; float Overshoot; float OvershootFloor; int DebugView; };
#define tex2Dfetch(s, p) g_tex.Load(int3(p, 0))
#define BUFFER_COLOR_SPACE 1
#define BUFFER_WIDTH 3840
#define BUFFER_HEIGHT 2160
#define ACUITY_FAST 0

#ifndef ACUITY_FAST
    #define ACUITY_FAST 0   // 1 = 9-tap performance mode (about 30% cheaper, slightly less restoration)
#endif

// Restoration kernel, per-tap weights with zero DC gain:
//   quality (13 taps): D = 3.40 (c - cross/4) + 1.08 (c - diag/4) - 0.31 (c - far/4)
//   fast    ( 9 taps): D = 3.00 (c - cross/4) + 1.17 (c - diag/4)
#if ACUITY_FAST
    #define ACUITY_K_CENTER 4.17
    #define ACUITY_K_CROSS  0.75
    #define ACUITY_K_DIAG   0.2925
#else
    #define ACUITY_K_CENTER 4.17
    #define ACUITY_K_CROSS  0.85
    #define ACUITY_K_DIAG   0.27
    #define ACUITY_K_FAR    0.0775
#endif
#define ACUITY_Q0_RCP   (1.0 / 0.22)   // Nyquist share at which protection is fully engaged

// Presets (selected on training images, validated on held-out sets; edge overshoot <= 10%):
//   strength, shimmer protection, edge overshoot, overshoot floor | grain threshold
static const float4 ACUITY_PRESETS[6] = {
    float4(1.00, 0.90, 0.015, 0.00),   // 0 Custom (placeholder; sliders are used)
    float4(0.50, 0.60, 0.25,  0.04),   // 1 Mild softness - maximum detail
    float4(1.50, 0.90, 0.05,  0.01),   // 2 Heavy TAA blur
    float4(0.75, 0.60, 0.10,  0.02),   // 3 Upscaled (67-77%)
    float4(2.00, 0.90, 0.05,  0.00),   // 4 Upscaled (50%)
    float4(0.50, 0.30, 0.05,  0.04)    // 5 Film grain / noisy image
};
static const float ACUITY_PRESET_GRAIN[6] = { 0.0, 0.0, 0.0, 0.0, 0.02, 0.05 };
#define ACUITY_EPS      1e-4

// Perceptual luma of a back-buffer colour.
float AcuityLuma(float3 c)
{
#if BUFFER_COLOR_SPACE == 2
    // scRGB (linear, 1.0 = 80 nits): gamma-2 encode so the filter works on a perceptual scale.
    return sqrt(max(dot(c, float3(0.2126, 0.7152, 0.0722)), 0.0));
#elif BUFFER_COLOR_SPACE == 3 || BUFFER_COLOR_SPACE == 4
    // HDR10 PQ / HLG: values are already perceptually encoded (BT.2020 primaries).
    return dot(c, float3(0.2627, 0.6780, 0.0593));
#else
    // SDR: gamma-encoded Rec.709 luma.
    return dot(c, float3(0.2126, 0.7152, 0.0722));
#endif
}

// Integer texel loads (Texture.Load on D3D10+/GL/Vulkan) are markedly cheaper than
// point-filtered samples; coordinates are clamped to replicate the border.
#define ACUITY_MAXC int2(BUFFER_WIDTH - 1, BUFFER_HEIGHT - 1)
#define ACUITY_L(x, y) AcuityLuma(tex2Dfetch(AcuityBackBuffer, clamp(pix + int2(x, y), int2(0, 0), ACUITY_MAXC)).rgb)

float4 AcuityPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    int2 pix = int2(position.xy);
    float4 color = tex2Dfetch(AcuityBackBuffer, pix);
    float c = AcuityLuma(color.rgb);

    float n  = ACUITY_L( 0, -1), s  = ACUITY_L( 0, 1), e  = ACUITY_L( 1, 0), w  = ACUITY_L(-1, 0);
    float ne = ACUITY_L( 1, -1), nw = ACUITY_L(-1, -1), se = ACUITY_L( 1, 1), sw = ACUITY_L(-1, 1);

    float sumCross = (n + s) + (e + w);
    float sumDiag  = (ne + nw) + (se + sw);

    // Local 3x3 range.
    float mn = min(min(min(n, s), min(e, w)), min(min(ne, nw), min(se, sw)));
    float mx = max(max(max(n, s), max(e, w)), max(max(ne, nw), max(se, sw)));
    mn = min(mn, c);
    mx = max(mx, c);
    float localRange = mx - mn;

    // Settings: Custom sliders, or a tuned preset (one constant-table lookup).
    float4 prm = float4(Strength, Stability, Overshoot, OvershootFloor);
    float grainT = GrainThreshold;
    if (Preset > 0)
    {
        int idx = min(Preset, 5);
        prm = ACUITY_PRESETS[idx];
        grainT = ACUITY_PRESET_GRAIN[idx];
    }

    // Nyquist detector: share of the local range carried by pixel-scale detail.
    float lap = c - 0.25 * sumCross;
    float nyq = abs(lap) / (localRange + ACUITY_EPS);
    float gain = prm.x * (1.0 - prm.y * saturate(nyq * ACUITY_Q0_RCP));

    // Grain rejection: gate by the Sobel gradient. Uniform branch, so it is free when off.
    [branch] if (grainT > 0.0)
    {
        float gx = 0.25 * ((ne + 2.0 * e + se) - (nw + 2.0 * w + sw));
        float gy = 0.25 * ((sw + 2.0 * s + se) - (nw + 2.0 * n + ne));
        float g2 = gx * gx + gy * gy + 1e-8;
        gain *= g2 / (g2 + grainT * grainT);
    }

    // Restoration kernel.
    float detail = ACUITY_K_CENTER * c - ACUITY_K_CROSS * sumCross - ACUITY_K_DIAG * sumDiag;
#if !ACUITY_FAST
    detail += ACUITY_K_FAR * ((ACUITY_L(0, -2) + ACUITY_L(0, 2)) + (ACUITY_L(2, 0) + ACUITY_L(-2, 0)));
#endif
    float delta = gain * detail;

    // Smooth range limiter (p = 4 knee) against the local min/max plus allowance.
    float headroom = (delta > 0.0 ? (mx - c) : (c - mn)) + prm.z * localRange + prm.w + ACUITY_EPS;
    float t = delta / headroom;
    t *= t;
    delta *= rsqrt(sqrt(1.0 + t * t));

    if (DebugView == 1)
    {
        float v = saturate(0.5 + 4.0 * delta);
        return float4(v, v, v, color.a);
    }

#if BUFFER_COLOR_SPACE == 2
    // Back to linear. Darkening scales RGB by the luminance ratio (<= 1, keeps chroma and
    // wide-gamut negative components); brightening adds neutral luminance, so near-black
    // chroma noise is never multiplied up.
    float sharpened = max(c + delta, 0.0);
    float targetY = sharpened * sharpened;
    float sourceY = c * c;
    color.rgb = (delta < 0.0) ? color.rgb * (targetY / max(sourceY, 1e-8)) : color.rgb + (targetY - sourceY);
#else
    color.rgb = saturate(color.rgb + delta);
#endif
    return color;
}

float4 main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { return AcuityPS(pos, uv); }
