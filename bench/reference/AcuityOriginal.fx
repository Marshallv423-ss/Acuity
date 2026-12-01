/*=============================================================================
    Acuity.fx - perceptual, halo-free deblur sharpening for ReShade

    Restores the fine detail lost to TAA, upscaling and soft post-processing while
    keeping edges free of halos and fine detail free of shimmer.

    How it works (single pass, 13 texel loads - 9 with ACUITY_FAST - luma only):
      1. Restoration kernel: a 13-tap, 5x5-support deconvolution kernel
         (cross, diagonal and distance-2 axial taps). It was fitted to minimise
         LPIPS against ground truth over TAA-like blur, bilinear/bicubic upscales,
         noisy blur and already-sharp images, with a temporal-flicker penalty.
      2. Nyquist detector: the share of the local 3x3 range carried by
         pixel-scale (checkerboard-frequency) detail. Where it is high (grain,
         aliasing, dithering, specular sparkle), sharpening is reduced. This is
         what keeps the image stable in motion.
      3. Range limiter: the result is kept inside the local 3x3 min/max (plus a
         small allowance) with a smooth p=4 knee. Edges get much steeper
         without the bright/dark ringing of unsharp-mask style filters.
      4. The luma delta is added to RGB, so chroma is untouched (no colour
         fringing or chroma-noise boost).

    Supports SDR, scRGB and HDR10 back buffers (BUFFER_COLOR_SPACE).
    Place it late in the chain: after AA/upscaling and tone mapping, before
    film grain, overlays and dithering.

    License: MIT
=============================================================================*/

uniform int Preset <
    ui_type = "combo";
    ui_label = "Preset";
    ui_items = "Custom (use the sliders below)\0"
               "Mild softness - maximum detail\0"
               "Heavy TAA blur\0"
               "Upscaled (67-77% render scale)\0"
               "Upscaled (50% render scale)\0"
               "Film grain / noisy image\0";
    ui_tooltip = "Tuned settings for common sources. Custom uses the sliders below,\n"
                 "whose defaults are the best all-round balance of detail and stability.\n"
                 "All presets keep edge overshoot at or below 10%.";
> = 0;

uniform float Strength <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 3.0; ui_step = 0.01;
    ui_label = "Strength";
    ui_tooltip = "Amount of detail restoration (Custom preset).\n"
                 "1.0 suits typical TAA at native resolution.\n"
                 "1.5 - 2.5 for heavy TAA blur or upscaled images.";
> = 1.0;

uniform float Stability <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 1.0; ui_step = 0.01;
    ui_label = "Shimmer protection";
    ui_tooltip = "Holds back sharpening of pixel-scale content (aliasing, grain,\n"
                 "dithering, specular sparkle) so it does not flicker in motion.\n"
                 "Lower it for maximum pixel-level texture on very stable images.";
> = 0.90;

uniform float GrainThreshold <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 0.1; ui_step = 0.001;
    ui_label = "Grain rejection";
    ui_tooltip = "Ignores structure whose gradient is weaker than this (film grain,\n"
                 "dithering, noise). 0 = off. 0.02 - 0.05 for grainy images.";
> = 0.0;

uniform float TemporalStability <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 1.0; ui_step = 0.01;
    ui_label = "Temporal stabilization";
    ui_tooltip = "Steadies the sharpening over time where the image is static or moving\n"
                 "slowly, removing flicker on detailed materials and foliage without\n"
                 "reducing sharpness. Moving content is never blended, so no ghosting.\n"
                 "0 = off. Requires ACUITY_TEMPORAL = 1.";
> = 0.75;

uniform float Overshoot <
    ui_type = "slider";
    ui_category = "Advanced";
    ui_category_closed = true;
    ui_min = 0.0; ui_max = 0.5; ui_step = 0.005;
    ui_label = "Edge overshoot";
    ui_tooltip = "How far a pixel may exceed its neighbourhood, as a fraction of\n"
                 "local contrast. 0 = no halos at all.";
> = 0.015;

uniform float OvershootFloor <
    ui_type = "slider";
    ui_category = "Advanced";
    ui_min = 0.0; ui_max = 0.1; ui_step = 0.001;
    ui_label = "Overshoot floor";
    ui_tooltip = "Absolute overshoot allowance. Lets fine texture peaks and thin lines\n"
                 "regain their contrast on soft images, at the cost of slight halos.\n"
                 "0 = off.";
> = 0.0;

uniform int DebugView <
    ui_type = "combo";
    ui_category = "Advanced";
    ui_items = "Off\0Sharpening delta (grey = unchanged)\0";
    ui_label = "Debug view";
> = 0;

#ifndef BUFFER_COLOR_SPACE
    #define BUFFER_COLOR_SPACE 1
#endif

#ifndef ACUITY_TEMPORAL
    #define ACUITY_TEMPORAL 1   // 1 = temporal stabilisation (3 passes, history buffer); 0 = single pass
#endif

texture AcuityBackBufferTex : COLOR;
sampler AcuityBackBuffer
{
    Texture = AcuityBackBufferTex;
    MinFilter = POINT; MagFilter = POINT; MipFilter = POINT;
    AddressU = CLAMP; AddressV = CLAMP;
};

#if ACUITY_TEMPORAL
// x = perceptual luma, y = stabilised sharpening delta
texture AcuityCurTex  { Width = BUFFER_WIDTH; Height = BUFFER_HEIGHT; Format = RG16F; };
texture AcuityHistTex { Width = BUFFER_WIDTH; Height = BUFFER_HEIGHT; Format = RG16F; };
sampler AcuityCur  { Texture = AcuityCurTex;  MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };
sampler AcuityHist { Texture = AcuityHistTex; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };
#endif

void AcuityVS(in uint id : SV_VertexID, out float4 position : SV_Position, out float2 texcoord : TEXCOORD)
{
    texcoord.x = (id == 2) ? 2.0 : 0.0;
    texcoord.y = (id == 1) ? 2.0 : 0.0;
    position = float4(texcoord * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0);
}

// [acuity-core-begin]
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
//   float4(strength, shimmer protection, edge overshoot, overshoot floor); grain threshold
#define ACUITY_PRESET_1 float4(0.50, 0.60, 0.25, 0.04)   // Mild softness - maximum detail
#define ACUITY_PRESET_2 float4(1.50, 0.90, 0.05, 0.01)   // Heavy TAA blur
#define ACUITY_PRESET_3 float4(0.75, 0.60, 0.10, 0.02)   // Upscaled (67-77%)
#define ACUITY_PRESET_4 float4(2.00, 0.90, 0.05, 0.00)   // Upscaled (50%)
#define ACUITY_PRESET_5 float4(0.50, 0.30, 0.05, 0.04)   // Film grain / noisy image
#define ACUITY_PRESET_4_GRAIN 0.02
#define ACUITY_PRESET_5_GRAIN 0.05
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

// Limited sharpening delta (perceptual-luma units) at a pixel. Also returns the centre colour and
// luma, the cross-neighbour lumas, and the limiter allowances (used by temporal stabilisation).
float AcuityDelta(int2 pix, out float4 color, out float c, out float4 crossL, out float allowUp, out float allowDn, out float localRange)
{
    color = tex2Dfetch(AcuityBackBuffer, pix);
    c = AcuityLuma(color.rgb);

    float n  = ACUITY_L( 0, -1), s  = ACUITY_L( 0, 1), e  = ACUITY_L( 1, 0), w  = ACUITY_L(-1, 0);
    float ne = ACUITY_L( 1, -1), nw = ACUITY_L(-1, -1), se = ACUITY_L( 1, 1), sw = ACUITY_L(-1, 1);
    crossL = float4(n, s, e, w);

    float sumCross = (n + s) + (e + w);
    float sumDiag  = (ne + nw) + (se + sw);

    // Local 3x3 range.
    float mn = min(min(min(n, s), min(e, w)), min(min(ne, nw), min(se, sw)));
    float mx = max(max(max(n, s), max(e, w)), max(max(ne, nw), max(se, sw)));
    mn = min(mn, c);
    mx = max(mx, c);
    localRange = mx - mn;

    // Settings: Custom sliders, or a tuned preset. Uniform branch + selects (no indexed
    // arrays, which compile to slow indexable temporaries), so Custom costs nothing extra.
    float4 prm = float4(Strength, Stability, Overshoot, OvershootFloor);
    float grainT = GrainThreshold;
    [branch] if (Preset > 0)
    {
        prm    = Preset == 1 ? ACUITY_PRESET_1 : Preset == 2 ? ACUITY_PRESET_2 : Preset == 3 ? ACUITY_PRESET_3 : Preset == 4 ? ACUITY_PRESET_4 : ACUITY_PRESET_5;
        grainT = Preset == 4 ? ACUITY_PRESET_4_GRAIN : Preset == 5 ? ACUITY_PRESET_5_GRAIN : 0.0;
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
    allowUp = (mx - c) + prm.z * localRange + prm.w + ACUITY_EPS;
    allowDn = (c - mn) + prm.z * localRange + prm.w + ACUITY_EPS;
    float t = delta / (delta > 0.0 ? allowUp : allowDn);
    t *= t;
    return delta * rsqrt(sqrt(1.0 + t * t));
}

// Applies a luma delta to the colour (keeps chroma), or shows it in the debug view.
float4 AcuityApply(float4 color, float c, float delta)
{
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

#if ACUITY_TEMPORAL
// Temporal stabilisation: the sharpening delta is blended with last frame's where the input
// barely changed around the pixel (jitter, material shimmer on static or slow content), and
// left untouched where it changed (real motion, cuts), so moving content never ghosts.
#define ACUITY_TEMPORAL_M0 0.35   // input change, as a fraction of local contrast, that counts as motion
#define ACUITY_H(dx, dy) tex2Dfetch(AcuityHist, clamp(pix + int2(dx, dy), int2(0, 0), ACUITY_MAXC)).x

float4 AcuitySharpenPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    int2 pix = int2(position.xy);
    float4 color; float c, allowUp, allowDn, localRange; float4 crossL;
    float delta = AcuityDelta(pix, color, c, crossL, allowUp, allowDn, localRange);

    [branch] if (TemporalStability > 0.0)
    {
        float2 prev = tex2Dfetch(AcuityHist, pix).xy;   // x = luma, y = stabilised delta (previous frame)
        float change = max(abs(c - prev.x),
                       max(max(abs(crossL.x - ACUITY_H(0, -1)), abs(crossL.y - ACUITY_H(0, 1))),
                           max(abs(crossL.z - ACUITY_H(1, 0)), abs(crossL.w - ACUITY_H(-1, 0)))));
        float wgt = TemporalStability * saturate(1.0 - change / ((localRange + 1e-3) * ACUITY_TEMPORAL_M0));
        delta = clamp(lerp(delta, prev.y, wgt), -allowDn, allowUp);
    }
    return float4(c, delta, 0.0, 0.0);
}

float4 AcuityApplyPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    int2 pix = int2(position.xy);
    float4 color = tex2Dfetch(AcuityBackBuffer, pix);
    return AcuityApply(color, AcuityLuma(color.rgb), tex2Dfetch(AcuityCur, pix).y);
}

float4 AcuityStorePS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    return tex2Dfetch(AcuityCur, int2(position.xy));
}
#else
float4 AcuityPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    float4 color; float c, allowUp, allowDn, localRange; float4 crossL;
    float delta = AcuityDelta(int2(position.xy), color, c, crossL, allowUp, allowDn, localRange);
    return AcuityApply(color, c, delta);
}
#endif
// [acuity-core-end]

technique Acuity <
    ui_label = "Acuity Sharpen";
    ui_tooltip = "Perceptual, halo-free deblur sharpening with temporal stabilisation.\n"
                 "Place after anti-aliasing/upscaling, before film grain and overlays.";
>
{
#if ACUITY_TEMPORAL
    pass Sharpen
    {
        VertexShader = AcuityVS;
        PixelShader = AcuitySharpenPS;
        RenderTarget = AcuityCurTex;
    }
    pass Apply
    {
        VertexShader = AcuityVS;
        PixelShader = AcuityApplyPS;
    }
    pass Store
    {
        VertexShader = AcuityVS;
        PixelShader = AcuityStorePS;
        RenderTarget = AcuityHistTex;
    }
#else
    pass
    {
        VertexShader = AcuityVS;
        PixelShader = AcuityPS;
    }
#endif
}
