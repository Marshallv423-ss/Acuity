Texture2D g_tex : register(t0);
SamplerState g_point : register(s0);
SamplerState g_linear : register(s1);
cbuffer CB : register(b0) { float Strength; float Stability; float Overshoot; int DebugView; };
#define tex2D(s, uv) g_tex.Load(int3(g_p, 0))
static int2 g_sz; static int2 g_p;
#define tex2Doffset(s, uv, o) g_tex.Load(int3(clamp(g_p + (o), int2(0,0), g_sz - 1), 0))
#define BUFFER_COLOR_SPACE 1

// Restoration kernel (per-tap weights; zero DC gain):
//   D = 3.40 * (c - cross/4) + 1.08 * (c - diag/4) - 0.31 * (c - far/4)
#define ACUITY_K_CENTER 4.17
#define ACUITY_K_CROSS  0.85
#define ACUITY_K_DIAG   0.27
#define ACUITY_K_FAR    0.0775
#define ACUITY_Q0_RCP   (1.0 / 0.22)   // Nyquist share at which protection is fully engaged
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

#define ACUITY_L(x, y) AcuityLuma(tex2Doffset(AcuityBackBuffer, texcoord, int2(x, y)).rgb)

float4 AcuityPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    float4 color = tex2D(AcuityBackBuffer, texcoord);
    float c = AcuityLuma(color.rgb);

    float n  = ACUITY_L( 0, -1), s  = ACUITY_L( 0, 1), e  = ACUITY_L( 1, 0), w  = ACUITY_L(-1, 0);
    float ne = ACUITY_L( 1, -1), nw = ACUITY_L(-1, -1), se = ACUITY_L( 1, 1), sw = ACUITY_L(-1, 1);
    float far = ACUITY_L(0, -2) + ACUITY_L(0, 2) + ACUITY_L(2, 0) + ACUITY_L(-2, 0);

    float cross = (n + s) + (e + w);
    float diag  = (ne + nw) + (se + sw);

    // Local 3x3 range.
    float mn = min(min(min(n, s), min(e, w)), min(min(ne, nw), min(se, sw)));
    float mx = max(max(max(n, s), max(e, w)), max(max(ne, nw), max(se, sw)));
    mn = min(mn, c);
    mx = max(mx, c);
    float range = mx - mn;

    // Nyquist detector: share of the local range carried by pixel-scale detail.
    float lap = c - 0.25 * cross;
    float nyq = abs(lap) / (range + ACUITY_EPS);
    float gain = Strength * (1.0 - Stability * saturate(nyq * ACUITY_Q0_RCP));

    // Restoration kernel.
    float detail = ACUITY_K_CENTER * c - ACUITY_K_CROSS * cross - ACUITY_K_DIAG * diag + ACUITY_K_FAR * far;
    float delta = gain * detail;

    // Smooth range limiter (p = 4 knee) against the local min/max plus allowance.
    float headroom = (delta > 0.0 ? (mx - c) : (c - mn)) + Overshoot * range + ACUITY_EPS;
    float t = delta / headroom;
    t *= t;
    delta *= rsqrt(sqrt(1.0 + t * t));

    if (DebugView == 1)
        return float4(saturate(0.5 + 4.0 * delta).xxx, color.a);

#if BUFFER_COLOR_SPACE == 2
    // Back to linear: scale RGB by the luminance ratio (keeps chroma and wide-gamut
    // negative components intact).
    float sharpened = max(c + delta, 0.0);
    color.rgb *= (sharpened * sharpened) / max(c * c, 1e-8);
#else
    color.rgb = saturate(color.rgb + delta);
#endif
    return color;
}

float4 main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { uint w_, h_; g_tex.GetDimensions(w_, h_); g_sz = int2(w_, h_); g_p = int2(pos.xy); return AcuityPS(pos, uv); }
