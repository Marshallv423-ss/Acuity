/*
    Acuity | Local detail restoration for ReShade
    Install after anti-aliasing, upscaling and tone mapping, before optional grain.
    License: MIT
*/

#ifndef ACUITY_FAST
    #define ACUITY_FAST 0 // 0 HQ (21-texel estimator), 1 Fast (13-texel), 2 Lite (5-texel kernel, lowest cost)
#endif
#ifndef ACUITY_TEMPORAL
    #define ACUITY_TEMPORAL 1 // 1 correction history (D3D11+, OpenGL 4.3+, Vulkan; ignored elsewhere and in Lite), 0 spatial only
#endif
#ifndef ACUITY_COMPUTE
    #define ACUITY_COMPUTE 0 // 1 forces the shared-memory compute path for spatial mode (temporal mode always uses it)
#endif
#ifndef ACUITY_LITE_FAST_BAND
    #define ACUITY_LITE_FAST_BAND 0 // Lite only: 1 uses a 4-fetch mid-band kernel, about 15% faster at default, slightly less accurate on sharp content
#endif
#ifndef ACUITY_ADAPTIVE
    #define ACUITY_ADAPTIVE 1 // 0 fixed; 1 regional noise floor, softness gate and band term (Strength is used as set); 2 also scales strength by regional softness
#endif
#ifndef BUFFER_COLOR_SPACE
    #define BUFFER_COLOR_SPACE 1
#endif

// P21 research switches (bench/research/P21_RESEARCH.md); defaults reproduce P20.
#define X_GMODE 0
#define X_GTAU 100
#define X_GSTEP 50
#define X_GREFMS 1667
#define X_MOTION 0
#define X_MV0 5
#define X_MV1 15
#define X_MEXPL 0
#define X_MEXPL0 60
#define X_MEXPL1 30
#define X_COHR 0
#define X_ALLOWAX 0
#define X_PEAKMODEL 0
#define X_COHMARGIN 0
#define X_COHRSUP 0
#define X_RING 0
#define X_PMK 100
#define X_RCAL 0
#define X_RCAL_R 2258
#define X_RCAL_T 3045
#define X_SHRINKR 100
#define X_FLIPR 100
#define X_PEAKSUP 0
#define X_ISO 0
#define X_ISOPEAK 0
#define X_DIAGRATIO 0
#define X_CONFSTAB 0
#define X_CONFRAD 0
#define X_PEAKNP 0
#define X_TDSKIP 0
#define X_CONFMATCH 0
#define X_STILLCNT 0
#define X_STILLT 50
#define X_RUN 2
#define X_LAPSUP 0
#define X_LAPMIN 0
#define X_LAPRAMP 0
#define X_SCK 1.0
#define X_SGAIN 1000 // P22: internal Strength factor in 0.1% (1000 = 1.0, P20); keeps a candidate's equal-Strength intensity at production's
#define X_FPSNORM 0 // T12: temporal output scaled by 1 / (1 + X_FPSNORM/1000 * log2(16.67 / frame ms)) (60 fps intensity at every rate; 0 = P20)
#define X_SCLOG 0 // H15: scRGB working luma sqrt(Y)/(1+sqrt(Y)) up to 80 nits, 0.5 + ln(Y)/8 above (C1, one log2; may exceed 1; 0 = P20)
#define X_SCPQ 0 // H14: scRGB working luma sqrt(Y)/(1+sqrt(Y)) up to 80 nits, 0.5 + 1.265 (PQ(nits) - PQ(80)) above (C1, may exceed 1; 0 = P20)
#define _SC_PQ80 0.485856765
#define _SC_K 1.265
#define _SC_CAP 1.824756
#define X_SCPW 0 // H13: scRGB working curve r/(1+r) up to 80 nits, 1 - 0.5/sqrt(r) above (C1 join, more highlight resolution; 0 = P20)
#define X_M1Q 0      // M1q: HQ/Fast band routing of low-confidence pixels, ramped in by the regional noise floor (0 = P20)
#define X_M1QLO 1.0  // noise floor (8-bit codes) where the routing starts
#define X_M1QHI 2.0  // ... and is complete
#define _M1Q_Y0 (8.0 * (X_M1QLO / 255.0) * (X_M1QLO / 255.0))  // gate.y = 8 noise^2 at the start
#define X_NOISERAD 0 // T11b: history pull radius += X_NOISERAD% x regional noise floor (0 = P20)
#define X_NOISETOL 0 // T11: history-match tolerance += X_NOISETOL% x regional noise floor (0 = P20)
#define _XMASK (X_STILLCNT == 2 ? 0xFFF8u : 0xFFFCu)
#define X_PEAKCONF 0
#define X_SHOCK0 0
#define X_DIAGMARGIN 15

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
    ui_min = 0.0; ui_max = 4.0; ui_step = 0.01;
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
    ui_items = "Off\0Correction\0Restoration confidence\0Regional softness gate\0Regional noise floor\0Limiter attenuation\0";
    ui_tooltip = "Softness gate: white where a region reads soft (pixel-scale restoration), black where it reads sharp (mid-band boost).\nNoise floor: the regional grain threshold, white = 8 codes.\nLimiter attenuation: white where the local range limit removes the correction.";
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
#elif X_ISO
    // research (P21 F1): least-squares fit to P20's radial-mean response over 0.02-0.35 cycles/px, rotationally
    // consistent (axis/diagonal ratio 1.01-1.05 vs P20's 1.06-1.23 there)
    #define _ACUITY_CROSS 3.7014
    #define _ACUITY_DIAGONAL 0.0754
    #define _ACUITY_OUTER -0.4114
    #define _ACUITY_FREQ 0.159068
    #define _ACUITY_BASE 0.297029
    #define _ACUITY_RATIO 0.225806
    #define _ACUITY_TRANSITION 0.304537
    #define _ACUITY_MARGIN 0.006757
    #define _ACUITY_PEAK 1.091284
    #define _ACUITY_GRAIN 0.0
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
#if X_RCAL
    // research (P21 C1): confidence mapping refitted for an alternative estimator (1e-4 units)
    #undef _ACUITY_RATIO
    #undef _ACUITY_TRANSITION
    #define _ACUITY_RATIO (X_RCAL_R * 0.0001)
    #define _ACUITY_TRANSITION (X_RCAL_T * 0.0001)
#endif
#define _ACUITY_LITE_GAIN 3.75     // 4 x 0.9375: kernel weight times the strength mapping
#define _ACUITY_LITE_FREQ (1.0 / 0.22)
#define _ACUITY_LITE_MARGIN 0.015
// Rise of the centre above both neighbours, as a fraction of local contrast, that fully opens the peak allowance.
#define _ACUITY_PEAK_GATE 0.3
// Edge-directed terms (P17; since P18 also on the compute and temporal paths; HQ with ACUITY_ADAPTIVE >= 1). One full-resolution pre-pass holds, per pixel,
// the band term, the pixel-scale detail term and the tangent frame of the binomial-3x3-windowed structure tensor of
// Sobel luma gradients, computed from its own 5x5 luma window. Then:
// - Tangent band: the band term is averaged along the local edge tangent (taps at +-3 px, weight 0.33 each side),
//   capped at 1.25 x |own band term|, and blended with the own band term by the squared coherence.
// - Shock step: on coherent edges the band term moves by 0.5 x coherence^2 x (s - own band term) toward one explicit
//   shock-filter step s = (3x3 max - luma) where the second derivative along the gradient of the binomial-3x3-blurred
//   luma is negative, (3x3 min - luma) where it is positive; |s| <= 1.25 |own band term|, inside the 3x3 range.
// - Tangent detail: the pixel-scale detail term is averaged along the tangent (taps at +-2 px, weight 0.2,
//   coherence^4), faded out with regional softness 1.2 -> 1.6 and weighted by clamp((Strength - 1.2) / 0.8, 0, 1),
//   so it is off at Strength <= 1.2.
// - Chroma (SDR): each colour difference C = RGB - luma gets 0.5 x Strength x its band high-pass, limited to C's
//   3x3 range, weighted by regional softness clamp((m - 1.0) / 0.4, 0, 1) and by the luma term's grain support (P19);
//   added after the luma correction.
// ACUITY_TANGENT=0 removes the pre-pass and all four terms and gives P16's output exactly on the pixel and compute paths
// (the temporal path also follows P20's growing-correction rule).
#ifndef ACUITY_TANGENT
    #define ACUITY_TANGENT 1 // HQ: 1 edge-directed terms (P17); 0 P16 (one pass fewer, about 0.3 ms faster at 4K)
#endif
#define _ACUITY_TANGENT (ACUITY_TANGENT && ACUITY_ADAPTIVE && !_ACUITY_LITE && !_ACUITY_SPARSE)
#define _ACUITY_TANGENT_REACH 3.0
#define _ACUITY_TANGENT_WEIGHT 0.33
#define _ACUITY_TANGENT_CAP 1.25
#define _ACUITY_TANGENT_DETAIL_REACH 2.0
#define _ACUITY_TANGENT_DETAIL_WEIGHT 0.2
#define _ACUITY_DETAIL_FADE_START 1.2
#define _ACUITY_DETAIL_FADE_END 1.6
#define _ACUITY_DETAIL_RAMP_START 1.2
#define _ACUITY_DETAIL_RAMP_END 2.0
#if X_SHOCK0
#define _ACUITY_SHOCK_LAMBDA 0.0 // research (P21 G1): shock step ablated (ceiling for shock-side refinements)
#else
#define _ACUITY_SHOCK_LAMBDA 0.5
#endif
#define _ACUITY_SHOCK_CAP 1.25
#define _ACUITY_CHROMA (_ACUITY_TANGENT && _ACUITY_REGIONAL && BUFFER_COLOR_SPACE <= 1)
#define _ACUITY_CHROMA_LAMBDA 0.5
#define _ACUITY_CHROMA_START 1.0
#define _ACUITY_CHROMA_END 1.4
// Band term (HQ/Fast, regional modes). Where the region reads sharp (softness gate g < 1) the correction
// blends toward gain x Strength x (1 - Stability x Nyquist) x (luma - blur), a mid-band boost that shares the
// pixel-scale term's fine-pattern protection and has its own grain support at 3x the noise floor:
// amount = g x pixel-scale amount + (1 - g) x band amount. The 5x5 blur is separable
// [q/2, q/2, 1 - 2q, q/2, q/2] with q = 0.2: centre 0.36, the 8 axis texels 0.06, the 16 others 0.01.
#define _ACUITY_BAND_GAIN 4.0
#define _ACUITY_BAND_NOISE 3.0
#define _ACUITY_BAND_CENTER 0.36
#define _ACUITY_BAND_AXIS 0.06
#define _ACUITY_BAND_OFF 0.01

float4 AcuitySettings()
{
    float4 settings = Preset <= 0 ? float4(Strength, Stability, GrainThreshold, Overshoot) :
                      Preset == 1 ? float4(0.55, 0.62, 0.0, 0.0) :
                      Preset == 2 ? float4(1.85, 0.82, 0.0, 0.0) :
                      Preset == 3 ? float4(0.90, 0.73, 0.0, 0.025) :
                      Preset == 4 ? float4(1.45, 0.73, 0.0, 0.012) :
                                    float4(0.80, 0.62, 0.0, 0.0);
#if X_SGAIN != 1000
    settings.x *= X_SGAIN * 0.001;
#endif
    return clamp(settings, 0.0, float4(4.0, 1.0, 0.1, 0.2));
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
#if _ACUITY_LITE
    // Lite's derived constants: gain scale, protection, squared grain threshold, contrast margin.
    settings = float4(_ACUITY_LITE_GAIN * settings.x, saturate(settings.y + 0.17), settings.z * settings.z,
                      _ACUITY_LITE_MARGIN + settings.w);
#endif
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
    // SDR and HDR10/HLG back buffers are UNORM, so fetched values are already in [0, 1]. Dropping the
    // saturate here and in AcuityLuma/AcuityCue/the green gathers is bit-exact and 5-12% faster (O1).
    return color;
#endif
}

#if X_SCPQ
// research (P21 H14): SMPTE ST 2084 encode of nits, and sqrt(Y) (80-nit units) for an H14 working luma
float AcuityScPQ(float nits)
{
    float p = pow(max(nits, 0.0) * 1e-4, 0.1593017578125);
    return pow((0.8359375 + 18.8515625 * p) / (1.0 + 18.6875 * p), 78.84375);
}
float AcuityScRoot(float c)
{
    [branch] if (c <= 0.5)
        return c / (1.0 - c);
    float p = pow(max(_SC_PQ80 + (c - 0.5) * (1.0 / _SC_K), 0.0), 1.0 / 78.84375);
    float nits = 1e4 * pow(max(p - 0.8359375, 0.0) / max(18.8515625 - 18.6875 * p, 1e-6), 1.0 / 0.1593017578125);
    return sqrt(nits * (1.0 / 80.0));
}
#endif
float AcuityLuma(float3 color)
{
#if BUFFER_COLOR_SPACE == 2
    float rootY = sqrt(max(dot(AcuityFinite(color), float3(0.2126, 0.7152, 0.0722)), 0.0));
    // research (P21 H12k): r / (k + r) puts the knee at 80 k^2 nits (P17-P21: k = 1, 80 nits)
#if X_SCLOG
    return rootY <= 1.0 ? rootY / (1.0 + rootY) : 0.5 + 0.0866434 * log2(rootY * rootY);
#elif X_SCPQ
    return rootY <= 1.0 ? rootY / (1.0 + rootY) : 0.5 + _SC_K * (AcuityScPQ(80.0 * rootY * rootY) - _SC_PQ80);
#elif X_SCPW
    return rootY <= 1.0 ? rootY / (1.0 + rootY) : 1.0 - 0.5 * rsqrt(rootY);
#else
    return rootY / (X_SCK + rootY);
#endif
#elif BUFFER_COLOR_SPACE == 3 || BUFFER_COLOR_SPACE == 4
    return dot(color, float3(0.2627, 0.6780, 0.0593));
#else
    return dot(color, float3(0.2126, 0.7152, 0.0722));
#endif
}

// The HQ slope-overlap cue is a ratio, so it uses a cheaper channel than luma: green for SDR and
// HDR10 code values (equivalent on validation), perceptual luma for linear scRGB.
float AcuityCue(float3 color)
{
#if BUFFER_COLOR_SPACE == 2
    return AcuityLuma(color);
#else
    return color.g;
#endif
}

#define _ACUITY_FETCH(X, Y) tex2Dfetch(AcuityBackBuffer, clamp(pix + int2(X, Y), int2(0, 0), _ACUITY_LAST_PIXEL)).rgb
#define _ACUITY_SAMPLE(X, Y) AcuityLuma(_ACUITY_FETCH(X, Y))

// HQ estimator term: half the overlap, min(|a|, |b|) for same-signed slopes, and the total variation.
float2 AcuityOverlap(float left, float c, float right)
{
    float a = c - left;
    float b = right - c;
    return float2(a * b > 0.0 ? min(abs(a), abs(b)) : 0.0, abs(a) + abs(b));
}

// Regional statistics run in every tier whenever adaptive: noise floor, softness gate and band term.
#define _ACUITY_REGIONAL (ACUITY_ADAPTIVE >= 1)
#define _ACUITY_SCALE_STRENGTH (ACUITY_ADAPTIVE >= 2)
#if ACUITY_ADAPTIVE
// Regional noise floor (ACUITY_ADAPTIVE >= 1): the quietest 8x8 block of each 64 px cell (mean 2x2 checker
// magnitude) raises the grain threshold, so that noise is not amplified while Strength applies as set.
// Regional softness: the slope-overlap ratio pooled over a cell, weighted by total variation, measures how
// soft the region's edges are, as a multiplier m (0.5 sharp to 2 soft). The ratio is the median over the 3x3
// neighbouring cells, which removes estimation noise without letting an outlier cell (a HUD, a defocused
// patch) move its neighbours. The softness gate saturate(2m - 1) opens HQ and Fast's soft-peak allowance only
// where the region is soft, so already-resolved peaks in sharp regions are not pushed past their range, and
// blends every tier's pixel-scale term toward the band term where the region reads sharp. In mode 2
// (native-fidelity mode) m also scales Strength; on game upscaler output it reads nearly everything as sharp
// and halves Strength.
// Block pass: one texel per 8x8 block from 4 sites at distinct rows and columns, so the pattern cannot alias
// with periodic content. Cell pass: one texel per 64x64 cell. Scale pass: median and multiplier.
#define _ACUITY_BLOCKS_X ((BUFFER_WIDTH + 7) / 8)
#define _ACUITY_BLOCKS_Y ((BUFFER_HEIGHT + 7) / 8)
#define _ACUITY_CELLS_X ((_ACUITY_BLOCKS_X + 7) / 8)
#define _ACUITY_CELLS_Y ((_ACUITY_BLOCKS_Y + 7) / 8)
#define _ACUITY_ADAPT_SLOPE 4.0
#define _ACUITY_ADAPT_PIVOT 0.45
#define _ACUITY_ADAPT_LOW 0.5
#define _ACUITY_ADAPT_HIGH 2.0
#define _ACUITY_ADAPT_FLAT 1e-4 // cells with less total variation are neutral (ratio = pivot)
#define _ACUITY_NOISE_GAIN 1.0  // grain threshold = noise floor x this

texture AcuityBlockTex { Width = _ACUITY_BLOCKS_X; Height = _ACUITY_BLOCKS_Y; Format = RGBA32F; };
sampler AcuityBlocks { Texture = AcuityBlockTex; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };
texture AcuityCellTex { Width = _ACUITY_CELLS_X; Height = _ACUITY_CELLS_Y; Format = RG32F; };
sampler AcuityCells { Texture = AcuityCellTex; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };
texture AcuityScaleTex { Width = _ACUITY_CELLS_X; Height = _ACUITY_CELLS_Y; Format = RG32F; };
sampler AcuityScaleLinear { Texture = AcuityScaleTex; MinFilter = LINEAR; MagFilter = LINEAR; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };
#if (!_ACUITY_CS || _ACUITY_CHROMA) && BUFFER_COLOR_SPACE != 2
// Filtered backbuffer for the band term's off-axis quadrants (pixel-shader path) and the chroma term's quadrants
// (both paths; declared after the statistics textures so their bindings keep their order).
sampler AcuityBackBufferLinear
{
    Texture = AcuityBackBufferTex;
    MinFilter = LINEAR; MagFilter = LINEAR; MipFilter = POINT;
    AddressU = CLAMP; AddressV = CLAMP;
};
#define _ACUITY_QUAD(X, Y) AcuityLuma(tex2Dlod(AcuityBackBufferLinear, float4((float2(pix) + float2(0.5 + (X), 0.5 + (Y))) / float2(BUFFER_WIDTH, BUFFER_HEIGHT), 0.0, 0.0)).rgb)
#endif

void AcuityStatsVS(uint id : SV_VertexID, out float4 pos : SV_Position, out float2 uv : TEXCOORD0)
{
    uv = float2(id == 2 ? 2.0 : 0.0, id == 1 ? 2.0 : 0.0);
    pos = float4(uv * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0);
}

// Overlap and total variation of the horizontal and vertical cue triplets centred on pix, the summed
// |2x2 checker| of the quads above-left and below-right of pix, and a site count (all zero outside the frame).
float4 AcuitySite(int2 pix)
{
    float inside = (pix.x <= _ACUITY_LAST_PIXEL.x && pix.y <= _ACUITY_LAST_PIXEL.y) ? 1.0 : 0.0;
#if BUFFER_COLOR_SPACE == 2
    float c = AcuityCue(_ACUITY_FETCH(0, 0));
    float l = AcuityCue(_ACUITY_FETCH(-1, 0)), r = AcuityCue(_ACUITY_FETCH(1, 0));
    float u = AcuityCue(_ACUITY_FETCH(0, -1)), d = AcuityCue(_ACUITY_FETCH(0, 1));
    float ul = AcuityCue(_ACUITY_FETCH(-1, -1)), dr = AcuityCue(_ACUITY_FETCH(1, 1));
#else
    // Two green gathers return the quads (up-left, up, left, centre) and (centre, right, down, down-right).
    // The coordinates sit a quarter texel inside the top-left texel of each 2x2 footprint; CLAMP
    // addressing replicates the border like the clamped fetches.
    float4 g0 = tex2DgatherG(AcuityBackBuffer, (float2(pix) - 0.25) * float2(BUFFER_RCP_WIDTH, BUFFER_RCP_HEIGHT));
    float4 g1 = tex2DgatherG(AcuityBackBuffer, (float2(pix) + 0.75) * float2(BUFFER_RCP_WIDTH, BUFFER_RCP_HEIGHT));
    float c = g0.y, l = g0.x, u = g0.z, ul = g0.w;
    float r = g1.z, d = g1.x, dr = g1.y;
#endif
    float checker = abs((ul - u) - (l - c)) + abs((c - r) - (d - dr));
    return inside * float4(AcuityOverlap(l, c, r) + AcuityOverlap(u, c, d), checker, 1.0);
}

float4 AcuityBlockPS(float4 position : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    // Four sites per 8x8 block, at distinct rows and columns (x, y) = (1, 0), (5, 3), (2, 4), (6, 7).
    // Four sites match eight on validation; two, or any regular lattice, alias with periodic content.
    int2 origin = int2(position.xy) * 8;
    return (AcuitySite(origin + int2(1, 0)) + AcuitySite(origin + int2(5, 3))) +
           (AcuitySite(origin + int2(2, 4)) + AcuitySite(origin + int2(6, 7)));
}

// Cell ratio (the pivot for nearly flat cells) and noise floor: the lowest mean |checker| of its blocks.
float2 AcuityCellPS(float4 position : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    int2 origin = int2(position.xy) * 8;
    float2 sum = float2(0.0, 0.0);
    float quiet = 1e6;
    [unroll] for (int y = 0; y < 8; y++)
    {
        [unroll] for (int x = 0; x < 8; x++)
        {
            int2 block = origin + int2(x, y);
            float4 stats = tex2Dfetch(AcuityBlocks, block);
            [flatten] if (block.x < _ACUITY_BLOCKS_X && block.y < _ACUITY_BLOCKS_Y && stats.w > 0.0)
            {
                sum += stats.xy;
                quiet = min(quiet, stats.z / (2.0 * stats.w));
            }
        }
    }
    float ratio = sum.y > _ACUITY_ADAPT_FLAT ? 2.0 * sum.x / sum.y : _ACUITY_ADAPT_PIVOT;
    return float2(ratio, quiet < 1e5 ? quiet : 0.0);
}

#define _ACUITY_SORT(p_, q_) { float t_ = min(p_, q_); q_ = max(p_, q_); p_ = t_; }

// Median ratio of the 3x3 neighbouring cells (border cells replicated) -> strength multiplier; noise floor.
float2 AcuityScalePS(float4 position : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    int2 cell = int2(position.xy);
    int2 last = int2(_ACUITY_CELLS_X - 1, _ACUITY_CELLS_Y - 1);
    int2 lo = max(cell - 1, 0), hi = min(cell + 1, last);
    float v0 = tex2Dfetch(AcuityCells, int2(lo.x, lo.y)).x, v1 = tex2Dfetch(AcuityCells, int2(cell.x, lo.y)).x;
    float v2 = tex2Dfetch(AcuityCells, int2(hi.x, lo.y)).x, v3 = tex2Dfetch(AcuityCells, int2(lo.x, cell.y)).x;
    float2 centre = tex2Dfetch(AcuityCells, cell).xy;
    float v4 = centre.x, v5 = tex2Dfetch(AcuityCells, int2(hi.x, cell.y)).x;
    float v6 = tex2Dfetch(AcuityCells, int2(lo.x, hi.y)).x, v7 = tex2Dfetch(AcuityCells, int2(cell.x, hi.y)).x;
    float v8 = tex2Dfetch(AcuityCells, int2(hi.x, hi.y)).x;
    // Median-of-9 exchange network (19 min/max pairs); the median ends in v4.
    _ACUITY_SORT(v1, v2) _ACUITY_SORT(v4, v5) _ACUITY_SORT(v7, v8)
    _ACUITY_SORT(v0, v1) _ACUITY_SORT(v3, v4) _ACUITY_SORT(v6, v7)
    _ACUITY_SORT(v1, v2) _ACUITY_SORT(v4, v5) _ACUITY_SORT(v7, v8)
    _ACUITY_SORT(v0, v3) _ACUITY_SORT(v5, v8) _ACUITY_SORT(v4, v7)
    _ACUITY_SORT(v3, v6) _ACUITY_SORT(v1, v4) _ACUITY_SORT(v2, v5)
    _ACUITY_SORT(v4, v7) _ACUITY_SORT(v4, v2) _ACUITY_SORT(v6, v4)
    _ACUITY_SORT(v4, v2)
    float scale = clamp(1.0 + _ACUITY_ADAPT_SLOPE * (v4 - _ACUITY_ADAPT_PIVOT), _ACUITY_ADAPT_LOW, _ACUITY_ADAPT_HIGH);
    return float2(scale, centre.y);
}

// Hardware bilinear interpolation between cell centres (one fetch; CLAMP replicates the border cells).
// The texel-space position (pix + 0.5) / 64 - 0.5 is a multiple of 1/128. The extra 1/1024 texel keeps
// coordinate rounding from crossing a 1/256 step of the filter weights, so the weight is exactly that
// multiple on hardware with 8-bit filter fractions.
// Returns the settings with the grain threshold raised to the regional noise floor (and, in mode 2, the
// strength scaled), and gate = (softness gate, band threshold^2 - settings.z^2). Lite stores the squared threshold.
float4 AcuityRegional(float4 settings, int2 pix, out float2 gate)
{
    float2 texel = (float2(pix) + 0.5) * (1.0 / 64.0) + (1.0 / 1024.0);
    float4 uvl = float4(texel / float2(_ACUITY_CELLS_X, _ACUITY_CELLS_Y), 0.0, 0.0);
    float2 region = tex2Dlod(AcuityScaleLinear, uvl).xy;
    float noise = _ACUITY_NOISE_GAIN * region.y;
    gate = float2(saturate(2.0 * region.x - 1.0), (_ACUITY_BAND_NOISE * _ACUITY_BAND_NOISE - 1.0) * (noise * noise));
#if _ACUITY_SCALE_STRENGTH
    settings.x *= region.x;
#endif
#if _ACUITY_LITE
    settings.z += noise * noise;
#else
    settings.z = sqrt(settings.z * settings.z + noise * noise);
#endif
    return settings;
}
// Regional softness m at this pixel (the same lookup as above), for the tangent-detail fade and the chroma weight.
float AcuityRegionSoftness(int2 pix)
{
    float2 texel = (float2(pix) + 0.5) * (1.0 / 64.0) + (1.0 / 1024.0);
    return tex2Dlod(AcuityScaleLinear, float4(texel / float2(_ACUITY_CELLS_X, _ACUITY_CELLS_Y), 0.0, 0.0)).x;
}
#else
float4 AcuityRegional(float4 settings, int2 pix, out float2 gate)
{
    gate = float2(1.0, 0.0);
    return settings;
}
#endif

// Band high-pass: luma minus the 5x5 blur, from the centre, the axis sum and the off-axis sum.
float AcuityBand(float c, float axis, float off)
{
    return c - (_ACUITY_BAND_CENTER * c + _ACUITY_BAND_AXIS * axis + _ACUITY_BAND_OFF * off);
}

#if _ACUITY_TANGENT
// Pre-pass texture: band term, detail term, and the tangent frame as the coherence-weighted doubled angle
// coherence x (cos 2a, sin 2a); the frame length carries +2 where the shock step takes the 3x3 maximum.
texture AcuityGradientTex { Width = BUFFER_WIDTH; Height = BUFFER_HEIGHT; Format = RGBA16F; };
sampler AcuityGradient { Texture = AcuityGradientTex; MinFilter = POINT; MagFilter = POINT; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };
sampler AcuityGradientLinear { Texture = AcuityGradientTex; MinFilter = LINEAR; MagFilter = LINEAR; MipFilter = POINT; AddressU = CLAMP; AddressV = CLAMP; };

// Pre-pass from the pixel's own 5x5 luma window. Sobel gradients of the 3x3 centre texels that lie beyond the image
// border replicate the border texel's gradient.
float4 AcuityGradientPS(float4 position : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    int2 pix = int2(position.xy);
    float L[25]; // L[5 * row + column], offsets -2..2
    [unroll] for (int y = 0; y < 5; y++)
        [unroll] for (int x = 0; x < 5; x++)
            L[5 * y + x] = _ACUITY_SAMPLE(x - 2, y - 2);
    float c = L[12];
    float n = L[7], s = L[17], w = L[11], e = L[13];
    float nw = L[6], ne = L[8], sw = L[16], se = L[18];
    float nn = L[2], ss = L[22], ww = L[10], ee = L[14];
    float axis = ((n + s) + (w + e)) + ((nn + ss) + (ww + ee));
    float off = ((nw + ne) + (sw + se)) + ((L[5] + L[9]) + (L[15] + L[19])) +
                ((L[1] + L[21]) + (L[3] + L[23])) + ((L[0] + L[4]) + (L[20] + L[24]));
    float gx[9], gy[9]; // Sobel at the 3x3 centre texels, [3 * row + column]
    [unroll] for (int j = 0; j < 3; j++)
        [unroll] for (int i = 0; i < 3; i++)
        {
            int o = 5 * j + i;
            gx[3 * j + i] = ((L[o + 2] - L[o]) + 2.0 * (L[o + 7] - L[o + 5])) + (L[o + 12] - L[o + 10]);
            gy[3 * j + i] = ((L[o + 10] - L[o]) + 2.0 * (L[o + 11] - L[o + 1])) + (L[o + 12] - L[o + 2]);
        }
    bool left = pix.x == 0, right = pix.x == _ACUITY_LAST_PIXEL.x, top = pix.y == 0, bottom = pix.y == _ACUITY_LAST_PIXEL.y;
    [unroll] for (int k = 0; k < 3; k++)
    {
        if (left) { gx[3 * k] = gx[3 * k + 1]; gy[3 * k] = gy[3 * k + 1]; }
        if (right) { gx[3 * k + 2] = gx[3 * k + 1]; gy[3 * k + 2] = gy[3 * k + 1]; }
    }
    [unroll] for (int k2 = 0; k2 < 3; k2++)
    {
        if (top) { gx[k2] = gx[3 + k2]; gy[k2] = gy[3 + k2]; }
        if (bottom) { gx[6 + k2] = gx[3 + k2]; gy[6 + k2] = gy[3 + k2]; }
    }
    float3 t = 0.0;
    [unroll] for (int m = 0; m < 9; m++)
    {
        int row = m / 3, col = m - 3 * row;
        t += ((2 - abs(col - 1)) * (2 - abs(row - 1)) * 0.0625) * float3(gx[m] * gx[m], gy[m] * gy[m], gx[m] * gy[m]);
    }
    float split = t.x - t.y;
    float d = sqrt(split * split + 4.0 * t.z * t.z);
    float coherence = d / (t.x + t.y + 1e-10);
    coherence *= coherence;
    float2 angle = d > 0.0 ? float2(split, 2.0 * t.z) / d : float2(1.0, 0.0);
    float near = 0.25 * (((c - w) + (c - e)) + ((c - n) + (c - s)));
    float diag = 0.25 * (((c - nw) + (c - ne)) + ((c - sw) + (c - se)));
    float far = 0.25 * (((c - ww) + (c - ee)) + ((c - nn) + (c - ss)));
    float detail = _ACUITY_CROSS * near + _ACUITY_DIAGONAL * diag + _ACUITY_OUTER * far;
    // Shock side: binomial [1, 2, 1] / 4 blur at the 3x3 centre texels (texels beyond the border replicate the
    // border's blurred value), then the second derivative along its gradient.
    // A negative value is stored as +2 on the frame length (coherence^2 <= 1).
    float b[9];
    [unroll] for (int bj = 0; bj < 3; bj++)
        [unroll] for (int bi = 0; bi < 3; bi++)
        {
            int o = 5 * bj + bi;
            b[3 * bj + bi] = 0.0625 * (((L[o] + L[o + 2]) + (L[o + 10] + L[o + 12])) +
                                       2.0 * ((L[o + 1] + L[o + 11]) + (L[o + 5] + L[o + 7])) + 4.0 * L[o + 6]);
        }
    [unroll] for (int bk = 0; bk < 3; bk++)
    {
        if (left) b[3 * bk] = b[3 * bk + 1];
        if (right) b[3 * bk + 2] = b[3 * bk + 1];
    }
    [unroll] for (int bk2 = 0; bk2 < 3; bk2++)
    {
        if (top) b[bk2] = b[3 + bk2];
        if (bottom) b[6 + bk2] = b[3 + bk2];
    }
    float sx = 0.5 * (b[5] - b[3]), sy = 0.5 * (b[7] - b[1]);
    float sxx = (b[5] - 2.0 * b[4]) + b[3], syy = (b[7] - 2.0 * b[4]) + b[1];
    float sxy = 0.25 * ((b[8] - b[6]) - (b[2] - b[0]));
    float lnn = (sx * sx) * sxx + 2.0 * (sx * sy) * sxy + (sy * sy) * syy;
    coherence += lnn < 0.0 ? 2.0 : 0.0;
    return float4(AcuityBand(c, axis, off), detail, coherence * angle);
}

// Unit edge tangent (xy) and coherence ((l1 - l2) / (l1 + l2))^2 (z) of the windowed structure tensor.
float3 AcuityTangentFrame(int2 pix)
{
    // The pre-pass stored coherence x (cos 2a, sin 2a) of the edge normal angle a; the tangent is the normal turned
    // 90 degrees. The length carries the shock-side flag (+2), so cos 2a uses the full length and the flag is removed
    // from the coherence afterwards.
    float2 stored = tex2Dfetch(AcuityGradient, pix).zw;
    float strength = length(stored);
    float cos2p = strength > 0.0 ? stored.x / strength : 1.0;
    float nxp = sqrt(saturate(0.5 + 0.5 * cos2p));
    float nyp = (stored.y < 0.0 ? -1.0 : 1.0) * sqrt(saturate(0.5 - 0.5 * cos2p));
    strength -= strength > 1.5 ? 2.0 : 0.0;
    return float3(-nyp, nxp, strength);
}

// Tangent detail: blend weight coherence^4 (x) and the two tangent taps of the detail term at +-2 px (y).
float2 AcuityTangentDetail(int2 pix, float3 frame)
{
    float blend = frame.z * frame.z;
    blend *= blend;
    float2 size = float2(BUFFER_WIDTH, BUFFER_HEIGHT);
    float2 center = (float2(pix) + 0.5) / size;
    float2 reach = (_ACUITY_TANGENT_DETAIL_REACH * frame.xy) / size;
    float sides = tex2Dlod(AcuityGradientLinear, float4(center + reach, 0.0, 0.0)).y +
                  tex2Dlod(AcuityGradientLinear, float4(center - reach, 0.0, 0.0)).y;
    return float2(blend, sides);
}

// True where the pre-pass found a negative second derivative along the gradient (shock toward the 3x3 maximum).
bool AcuityShockConcave(int2 pix)
{
    return length(tex2Dfetch(AcuityGradient, pix).zw) > 1.5;
}

// Band term averaged along the tangent, blended by coherence^2 and capped at 1.25 x |own band term|, so the
// smoothed term may cancel noise but not concentrate energy onto a stroke (HUD text peaks).
float AcuityTangentBand(int2 pix, float band, float3 frame)
{
    float blend = frame.z * frame.z;
    float2 size = float2(BUFFER_WIDTH, BUFFER_HEIGHT);
    float2 center = (float2(pix) + 0.5) / size;
    float2 reach = (_ACUITY_TANGENT_REACH * frame.xy) / size;
    float sides = tex2Dlod(AcuityGradientLinear, float4(center + reach, 0.0, 0.0)).x +
                  tex2Dlod(AcuityGradientLinear, float4(center - reach, 0.0, 0.0)).x;
    float smooth = (1.0 - 2.0 * _ACUITY_TANGENT_WEIGHT) * band + _ACUITY_TANGENT_WEIGHT * sides;
    float cap = _ACUITY_TANGENT_CAP * abs(band);
    return clamp(lerp(band, smooth, blend), -cap, cap);
}

// Tangent detail term (weight x, tap sum y). It fades out where the region reads very soft (m 1.2 -> 1.6): there the
// pixel-scale term restores genuine blur (e.g. spatial upscaling) and tangent smoothing would remove real detail. It
// ramps in with the user Strength (off at <= 1.2, full from 2.0). Shared by the pixel and compute paths.
float2 AcuityTangentDetailTerm(int2 pix, float3 frame)
{
#if X_TDSKIP
    // research (P21 E1): below the Strength ramp the term's weight is exactly 0 and lerp(detail, x, 0) = detail, so
    // the two bilinear pre-pass fetches and the regional lookup are skipped (uniform branch; bit-exact).
    [branch] if (AcuitySettings().x <= _ACUITY_DETAIL_RAMP_START)
        return float2(0.0, 0.0);
#endif
    float2 tangentDetail = AcuityTangentDetail(pix, frame);
    tangentDetail.x *= saturate((_ACUITY_DETAIL_FADE_END - AcuityRegionSoftness(pix)) * (1.0 / (_ACUITY_DETAIL_FADE_END - _ACUITY_DETAIL_FADE_START)));
    tangentDetail.x *= saturate((AcuitySettings().x - _ACUITY_DETAIL_RAMP_START) * (1.0 / (_ACUITY_DETAIL_RAMP_END - _ACUITY_DETAIL_RAMP_START)));
    return tangentDetail;
}

// Band term of the edge-directed path: the pre-pass band term (16-bit float), averaged along the tangent, plus the
// shock step toward the 3x3 maximum (top) or minimum (bottom) of luma. Shared by the pixel and compute paths.
float AcuityEdgeBand(int2 pix, float3 frame, float c, float top, float bottom)
{
    float own = tex2Dfetch(AcuityGradient, pix).x;
    float band = AcuityTangentBand(pix, own, frame);
    float limit = _ACUITY_SHOCK_CAP * abs(own);
    float shock = clamp((AcuityShockConcave(pix) ? top : bottom) - c, -limit, limit);
    return band + (_ACUITY_SHOCK_LAMBDA * (frame.z * frame.z)) * (shock - own);
}
#endif

// Fast estimator: x is the overlap of successive same-signed slopes, y their total variation.
float2 AcuityEvidence(float left, float c, float right)
{
    float a = c - left;
    float b = right - c;
    return float2(max(0.0, abs(a + b) - abs(a - b)), abs(a) + abs(b));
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
    float clip;
};

#if !_ACUITY_LITE
// Correction from the 13-texel luma neighbourhood and the slope-overlap ratio.
AcuityProbe AcuityResolve(float c, float n, float s, float w, float e, float nw, float ne, float sw, float se,
                          float nn, float ss, float ww, float ee, float ratio, float allowRatio, float coh, float signal, float4 settings, float minimum,
                          float band, float2 gate, float2 tangentDetail)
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
    float edge = (abs(e - w) + abs(s - n)) * 0.25;
#if X_PEAKSUP
    // research (P21 S1): directional line support. A thin line's centre has a near-zero central gradient, so the
    // grain support removed its correction wherever the noise floor is nonzero. A peak counts as structure when its
    // two neighbours along one of 4 orientations are peaks across the same direction too (an isolated impulse is not).
    float lineV = max(min(c - max(w, e), min(n - max(nw, ne), s - max(sw, se))), min(min(w, e) - c, min(min(nw, ne) - n, min(sw, se) - s)));
    float lineH = max(min(c - max(n, s), min(w - max(nw, sw), e - max(ne, se))), min(min(n, s) - c, min(min(nw, sw) - w, min(ne, se) - e)));
    float lineA = max(min(c - max(nw, se), min(ne - max(nn, ee), sw - max(ww, ss))), min(min(nw, se) - c, min(min(nn, ee) - ne, min(ww, ss) - sw)));
    float lineB = max(min(c - max(ne, sw), min(nw - max(nn, ww), se - max(ee, ss))), min(min(ne, sw) - c, min(min(nn, ww) - nw, min(ee, ss) - se)));
    float edgeOwn = edge;
#if X_PEAKCONF
    // research (P21 S1c): line support only as far as the slope-overlap evidence reads the region as blurred
    edge = max(edge, (X_PEAKSUP * 0.01) * probe.confidence * max(max(lineV, lineH), max(lineA, lineB)));
#else
    edge = max(edge, (X_PEAKSUP * 0.01) * max(max(lineV, lineH), max(lineA, lineB)));
#endif
#endif
    float supportPeak = support;
    [branch] if (settings.z > 0.0)
    {
        float threshold = settings.z;
        // The 1e-12 keeps the support continuous as the threshold falls to 0 on flat cues.
        supportPeak = support * ((edge * edge + 1e-12) / (edge * edge + threshold * threshold + 1e-12));
#if X_PEAKSUP && X_PEAKNP
        // research (P21 S1np): line support restores the line within the local range; the peak allowance (headroom
        // past the range) keeps P20's support, so the restored line is not pushed past its neighbourhood.
        float supportOwn = support * ((edgeOwn * edgeOwn + 1e-12) / (edgeOwn * edgeOwn + threshold * threshold + 1e-12));
        support = supportPeak;
        supportPeak = supportOwn;
        edge = edgeOwn;
#else
#if X_LAPSUP
        // research (P21 N2): the gradient is large on smooth ramps (defocus, sky gradients), where only the noise riding
        // on them is high-frequency, so gradient support passes that noise. Curvature energy (4-neighbour Laplacian at the
        // centre and the 1 px cross, existing taps) is near zero on ramps; X_LAPSUP % of the white-noise Laplacian energy
        // (1.25 threshold^2) is subtracted, Wiener-style.
        float lapC = c - 0.25 * ((n + s) + (w + e));
        float lapN = n - 0.25 * ((nn + c) + (nw + ne)), lapS = s - 0.25 * ((ss + c) + (sw + se));
        float lapW = w - 0.25 * ((ww + c) + (nw + sw)), lapE = e - 0.25 * ((ee + c) + (ne + se));
        float lapEnergy = (lapC * lapC + lapN * lapN + lapS * lapS + lapW * lapW + lapE * lapE) * 0.2;
        float lapNoise = 1.25 * threshold * threshold;
        float lapExcess = max(lapEnergy - (X_LAPSUP * 0.01) * lapNoise, 0.0);
#if X_LAPRAMP
        // research (P21 N2r): only on ramps. Fine texture (period <= ~8 px) has gradient^2 / curvature energy <~ 2;
        // structure wider than ~10 px (defocus, sky, shading gradients) far more. The curvature support blends in
        // from ratio X_LAPRAMP to 2 x X_LAPRAMP; textured pixels keep the gradient support.
        float rampness = saturate((edge * edge / (lapEnergy + 1e-12) - X_LAPRAMP) / X_LAPRAMP);
        supportPeak = lerp(supportPeak, min(supportPeak, support * ((lapExcess + 1e-12) / (lapExcess + lapNoise + 1e-12))), rampness);
#elif X_LAPMIN
        // research (P21 N2m): curvature support may only lower the gradient support (no extra gain at line centres)
        supportPeak = min(supportPeak, support * ((lapExcess + 1e-12) / (lapExcess + lapNoise + 1e-12)));
#else
        supportPeak = support * ((lapExcess + 1e-12) / (lapExcess + lapNoise + 1e-12));
#endif
#endif
        support = supportPeak;
#endif
    }

#if X_COHRSUP
    // research (P21 C8): C4's coherence shift only where the structure stands above the regional noise floor
    // (grain support), so grain riding on coherent structure keeps P20's confidence.
    float cohShift = (X_COHR * 0.01) * coh * (X_COHRSUP == 2 ? 1.0 : support);
#if X_COHRSUP == 2
    // research (P21 C9): the shift only at thin peaks (lines), not on edge shoulders, where it raised edge error
    float cPeakUp = max(max(c - max(w, e), c - max(n, s)), max(c - max(nw, se), c - max(ne, sw)));
    float cPeakDown = max(max(min(w, e) - c, min(n, s) - c), max(min(nw, se) - c, min(ne, sw) - c));
    cohShift *= saturate(max(cPeakUp, cPeakDown) / (_ACUITY_PEAK_GATE * probe.contrast + _ACUITY_EPS));
#endif
    probe.confidence = saturate((ratio + cohShift - _ACUITY_RATIO) / _ACUITY_TRANSITION);
    gain = settings.x * (1.0 - settings.y * nyquist) * lerp(_ACUITY_BASE, 1.0, probe.confidence);
    allowRatio = ratio + cohShift;
#endif
    float detail = _ACUITY_CROSS * near + _ACUITY_DIAGONAL * diag + _ACUITY_OUTER * far;
#if _ACUITY_TANGENT
    detail = lerp(detail, (1.0 - 2.0 * _ACUITY_TANGENT_DETAIL_WEIGHT) * detail + _ACUITY_TANGENT_DETAIL_WEIGHT * tangentDetail.y, tangentDetail.x);
#endif
    float amount = gain * support * detail;
    // Band term where the region reads sharp (see _ACUITY_BAND_GAIN); the caller passes band = 0 when gate.x = 1.
    float bandWeight = gate.x;
#if X_M1Q
    // research (P21 M1q): in noisy regions, low-confidence pixels take the band term (3x noise support) instead of the pixel term
    float noiseRamp = saturate((sqrt(max(gate.y, 0.0) * 0.125) * 255.0 - X_M1QLO) / (X_M1QHI - X_M1QLO));
    bandWeight *= 1.0 - noiseRamp * (1.0 - probe.confidence);
#endif
    [branch] if (bandWeight < 1.0)
    {
        float bandSupport = (edge * edge + 1e-12) / (edge * edge + (settings.z * settings.z + gate.y) + 1e-12);
        float bandGain = _ACUITY_BAND_GAIN * settings.x * (1.0 - settings.y * nyquist);
        amount = amount * bandWeight + (bandGain * band * bandSupport) * (1.0 - bandWeight);
    }
    float peak = gate.x;
    float extra = (_ACUITY_MARGIN + settings.w) * probe.contrast;
#if X_COHMARGIN
    // research (P21 L2): coherent edges get less headroom past the local range (their gain is raised by C4)
    extra *= 1.0 - (X_COHMARGIN * 0.01) * coh;
#endif
    float extraUp = extra, extraDown = extra;
#if X_RING
    // research (P21 L3): no new extrema past the 2 px support. The margin past the 3x3 range opens only as far as the
    // 2 px axis ring extends beyond it (x X_RING %), so a plateau shoulder (ring = 3x3 extreme) gets none.
    {
        float ringHigh = max(max(nn, ss), max(ww, ee)), ringLow = min(min(nn, ss), min(ww, ee));
        extraUp = min(extra, (X_RING * 0.01) * max(ringHigh - high, 0.0));
        extraDown = min(extra, (X_RING * 0.01) * max(low - ringLow, 0.0));
    }
#endif
    extraUp += minimum; extraDown += minimum;
    // The soft-peak allowance restores thin lines and dots, so it opens only where the centre rises
    // above (or dips below) both neighbours along an axis or diagonal. Edge shoulders never do, so
    // edges stay free of halos. It is also gated by regional softness (peak), see AcuityRegional.
    float peakUp = max(max(c - max(w, e), c - max(n, s)), max(c - max(nw, se), c - max(ne, sw)));
    float peakDown = max(max(min(w, e) - c, min(n, s) - c), max(min(nw, se) - c, min(ne, sw) - c));
    float peakScale = 1.0 / (_ACUITY_PEAK_GATE * probe.contrast + _ACUITY_EPS);
#if X_ISOPEAK
    // research (P21 F2): |far| (axis taps at 2 px) gives diagonal gratings 1.2-1.6x the allowance of axis gratings at
    // 0.16-0.25 cycles/px; a rotation-consistent fit from the same 13 taps (spread 1.02-1.06 up to 0.3 cycles/px).
    float isoFar = abs(-1.4427 * near + 1.3131 * diag + 0.6798 * far);
    float farSize = X_ISOPEAK == 2 ? max(abs(far), isoFar) : isoFar;
#else
    float farSize = abs(far);
#endif
    float peakAllowance = _ACUITY_PEAK * peak * saturate((allowRatio - _ACUITY_RATIO) / _ACUITY_TRANSITION) * supportPeak * farSize;
    float openUp = saturate(peakUp * peakScale), openDown = saturate(peakDown * peakScale);
#if X_PEAKMODEL
    {
        // research (P21 L1): supported-peak ceiling from a blurred-thin-line model. Across a thin line blurred by a
        // Gaussian of width sigma the profile heights over the 2 px background are h0 (centre) and h1 (1 px) with
        // h1 / h0 = exp(-1 / (2 sigma^2)); the line's area h0 sqrt(2 pi) sigma is what a sharp render concentrates
        // into about one pixel. So the centre needs at most h0 (sqrt(2 pi) sigma - 1) above its value; cap the
        // allowance there (X_PMK %), per axis profile (the one across the line: larger |h0|).
        float bgH = 0.5 * (ww + ee), bgV = 0.5 * (nn + ss);
        float h0H = c - bgH, h1H = 0.5 * (w + e) - bgH, h0V = c - bgV, h1V = 0.5 * (n + s) - bgV;
        bool useH = abs(h0H) >= abs(h0V);
        float h0 = useH ? h0H : h0V, h1 = useH ? h1H : h1V;
        float q = saturate(h1 / (h0 + (h0 >= 0.0 ? 1e-6 : -1e-6)));
        float sigma = sqrt(0.5 / max(-log(max(q, 1e-4)), 1e-3));
        float ceiling = abs(h0) * max(2.5066 * sigma - 1.0, 0.0) * (X_PMK * 0.01);
        peakAllowance = min(peakAllowance, ceiling);
    }
#endif
    probe.upper = (high - c) + extraUp + peakAllowance * openUp + _ACUITY_EPS;
    probe.lower = (c - low) + extraDown + peakAllowance * openDown + _ACUITY_EPS;
    float normalized = amount / (amount >= 0.0 ? probe.upper : probe.lower);
    normalized *= normalized;
    float attenuation = rsqrt(sqrt(1.0 + normalized * normalized));
    probe.delta = amount * attenuation;
    probe.clip = 1.0 - attenuation;
    return probe;
}

// Pixel-shader analysis, used for Fast mode and renderers without compute shaders.
AcuityProbe AcuityAnalyze(int2 pix, float3 color, float4 settings, float minimum, float2 gate)
{
    float c = AcuityLuma(color);
    float cohArg = 0.0;  // research (P21 L2): structure-tensor coherence for the limiter (set by C3)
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
    float allowRatio = ratio;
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
#if X_DIAGRATIO
    // research (P21 D1, pixel path only): the 18 diagonal triplets centred on the same 3x3 block. Horizontal and
    // vertical triplets see an oblique pattern's projected (lower) frequency, so P20's ratio reads oblique fine
    // patterns as smoother than axis patterns of the same frequency (spread 1.38 at 0.2 cycles/px; 1.13 with these).
    float qc22a = AcuityCue(_ACUITY_FETCH(-2, -2)), qc22b = AcuityCue(_ACUITY_FETCH(2, -2));
    float qc22c = AcuityCue(_ACUITY_FETCH(-2, 2)), qc22d = AcuityCue(_ACUITY_FETCH(2, 2));
    float2 diagonal = AcuityOverlap(qc22a, qnw, qc) + AcuityOverlap(qnn, qnw, qww) + AcuityOverlap(qnnw, qn, qe) +
                      AcuityOverlap(qnne, qn, qw) + AcuityOverlap(qnn, qne, qee) + AcuityOverlap(qc22b, qne, qc) +
                      AcuityOverlap(qwwn, qw, qs) + AcuityOverlap(qn, qw, qwws) + AcuityOverlap(qnw, qc, qse) +
                      AcuityOverlap(qne, qc, qsw) + AcuityOverlap(qn, qe, qees) + AcuityOverlap(qeen, qe, qs) +
                      AcuityOverlap(qww, qsw, qss) + AcuityOverlap(qc, qsw, qc22c) + AcuityOverlap(qw, qs, qsse) +
                      AcuityOverlap(qe, qs, qssw) + AcuityOverlap(qc, qse, qc22d) + AcuityOverlap(qee, qse, qss);
#if X_ALLOWAX
    float axisRatio = 2.0 * evidence.x / (evidence.y + 9.0 * _ACUITY_EPS);
#endif
#if X_DIAGRATIO == 1
    evidence = 0.5 * (evidence + diagonal);
#elif X_DIAGRATIO == 2
    // research (P21 D2): the orientation family that reads the block as smoother (max ratio)
    evidence = diagonal.x * evidence.y > evidence.x * diagonal.y ? diagonal : evidence;
#elif X_DIAGRATIO == 6
    // research (P21 D6): D2 with a margin, so near-equal (noise) readings keep the axis family
    evidence = diagonal.x * evidence.y > (1.0 + X_DIAGMARGIN * 0.01) * evidence.x * diagonal.y ? diagonal : evidence;
#elif X_DIAGRATIO == 7
    {
        // research (P21 D7): D2, except at strict 3x3 extrema (isolated impulses, grain peaks), which keep the axis family
        float hi8 = max(max(max(n, s), max(w, e)), max(max(nw, ne), max(sw, se)));
        float lo8 = min(min(min(n, s), min(w, e)), min(min(nw, ne), min(sw, se)));
        bool isolated = c > hi8 || c < lo8;
        evidence = (!isolated && diagonal.x * evidence.y > evidence.x * diagonal.y) ? diagonal : evidence;
    }
#elif X_DIAGRATIO == 8
    {
        // research (P21 C3): rotation-consistent ratio on coherent structure. Across structure with normal angle a the
        // axis triplets step cos a px (oblique reads smoother) while the diagonal triplets read axis structure exactly
        // (step 1) and 45 deg structure at sqrt 2. Weight of the diagonal family fitted on sinusoids (0.10-0.22 c/px)
        // and blurred edges (sigma 0.8-2.5) to reproduce the 0 deg ratio: 0.97 / 0.89 / 0.74 / 0.54 / 0.46 at 5 / 20 /
        // 30 / 40 / 45 deg, ~ 1 - 0.54 sin^4 2a (worst error 0.17 -> 0.03). Scaled by coherence: noise keeps P20's ratio.
        float3 orient = AcuityTangentFrame(pix);
        float s2a = 2.0 * orient.x * orient.y;
        s2a *= s2a;
        float wdiag = saturate(orient.z) * (1.0 - 0.54 * s2a * s2a);
        cohArg = saturate(orient.z);
        float rAxis = 2.0 * evidence.x / (evidence.y + 9.0 * _ACUITY_EPS);
        float rDiag = 2.0 * diagonal.x / (diagonal.y + 9.0 * _ACUITY_EPS);
        float rIso = lerp(rAxis, rDiag, wdiag);
#if X_COHR && !X_COHRSUP
        // research (P21 C4): edge-vs-texture separation from coherence for every orientation (the axis-only ratio
        // gave it to oblique edges only): lower the threshold on coherent structure by X_COHR (0.01 ratio units).
        rIso += (X_COHR * 0.01) * saturate(orient.z);
#endif
        evidence = float2(0.5 * rIso * (evidence.y + 9.0 * _ACUITY_EPS), evidence.y);
    }
#elif X_DIAGRATIO == 4
    // research (P21 D4): half way from the axis family to the smoother-reading family
    evidence = 0.5 * (evidence + (diagonal.x * evidence.y > evidence.x * diagonal.y ? diagonal : evidence));
#elif X_DIAGRATIO == 5
    {
        // research (P21 D5): blend toward the diagonal family by the local orientation (structure tensor): weight =
        // coherence x |sin 2a|, 0 on noise and on axis-aligned structure, 1 on coherent 45-degree structure.
        float3 orient = AcuityTangentFrame(pix);
        float wdiag = saturate(orient.z) * abs(2.0 * orient.x * orient.y);
        evidence = lerp(evidence, diagonal, wdiag);
    }
#elif X_DIAGRATIO == 3
    // research (P21 D3): the orientation family that reads the block as sharper (min ratio)
    evidence = diagonal.x * evidence.y < evidence.x * diagonal.y ? diagonal : evidence;
#endif
#endif
    float ratio = 2.0 * evidence.x / (evidence.y + 9.0 * _ACUITY_EPS);
#if X_ALLOWAX
    // research (P21 C5): the peak allowance keeps P20's axis-only confidence (overshoot control calibrated on it)
    float allowRatio = axisRatio;
#else
    float allowRatio = ratio;
#endif
    float signal = 0.0;
#endif
#if _ACUITY_TANGENT
    float3 frame = AcuityTangentFrame(pix);
    float2 tangentDetail = AcuityTangentDetailTerm(pix, frame);
#else
    float2 tangentDetail = 0.0;
#endif
    float band = 0.0;
#if X_M1Q
    [branch] if (gate.x < 1.0 || gate.y > _M1Q_Y0)
#else
    [branch] if (gate.x < 1.0)
#endif
    {
#if _ACUITY_TANGENT
        float top = max(max(c, max(max(n, s), max(w, e))), max(max(nw, ne), max(sw, se)));
        float bottom = min(min(c, min(min(n, s), min(w, e))), min(min(nw, ne), min(sw, se)));
        band = AcuityEdgeBand(pix, frame, c, top, bottom);
#else
        float axis = ((n + s) + (w + e)) + ((nn + ss) + (ww + ee));
#ifndef _ACUITY_QUAD
        float off = ((nw + ne) + (sw + se)) +
                    ((_ACUITY_SAMPLE(-2, -1) + _ACUITY_SAMPLE(2, -1)) + (_ACUITY_SAMPLE(-2, 1) + _ACUITY_SAMPLE(2, 1))) +
                    ((_ACUITY_SAMPLE(-1, -2) + _ACUITY_SAMPLE(1, -2)) + (_ACUITY_SAMPLE(-1, 2) + _ACUITY_SAMPLE(1, 2))) +
                    ((_ACUITY_SAMPLE(-2, -2) + _ACUITY_SAMPLE(2, -2)) + (_ACUITY_SAMPLE(-2, 2) + _ACUITY_SAMPLE(2, 2)));
#else
        // Luma is linear in the code values here, so one bilinear fetch at (+-1.5, +-1.5) is the mean of each
        // off-axis 2x2 quadrant (CLAMP replicates the border like the point taps).
        float off = 4.0 * ((_ACUITY_QUAD(-1.5, -1.5) + _ACUITY_QUAD(1.5, -1.5)) + (_ACUITY_QUAD(-1.5, 1.5) + _ACUITY_QUAD(1.5, 1.5)));
#endif
        band = AcuityBand(c, axis, off);
#endif
    }
    return AcuityResolve(c, n, s, w, e, nw, ne, sw, se, nn, ss, ww, ee, ratio, allowRatio, cohArg, signal, settings, minimum, band, gate, tangentDetail);
}

#endif

#if _ACUITY_LITE
// Lite: a 5-texel Laplacian with Nyquist protection and a smooth limit to the local range.
// It has no slope estimator, so it costs about as much as the cheapest common sharpeners.
// The shared sliders map onto its own scale: default strength 0.80 -> 0.75, protection 0.73 -> 0.90.
// Where the region reads sharp (ACUITY_ADAPTIVE >= 1), it blends toward the HQ band term, with Lite's own
// protection and Nyquist cue, under the same range limit.

float AcuityLiteDelta(int2 pix, float c, float4 settings, float minimum, float2 gate, out float clip)
{
    float n = _ACUITY_SAMPLE(0, -1), s = _ACUITY_SAMPLE(0, 1), w = _ACUITY_SAMPLE(-1, 0), e = _ACUITY_SAMPLE(1, 0);
    float lap = c - 0.25 * ((n + s) + (w + e));
    float low = min(min(min(n, s), min(w, e)), c);
    float high = max(max(max(n, s), max(w, e)), c);
    float range = high - low;
    float nyquist = saturate(abs(lap) / (range + _ACUITY_EPS) * _ACUITY_LITE_FREQ);
    float protect = 1.0 - settings.y * nyquist;
    float edge = (abs(e - w) + abs(s - n)) * 0.25;
    float gain = settings.x * protect;
    [branch] if (settings.z > 0.0)
        gain *= (edge * edge + 1e-12) / (edge * edge + settings.z + 1e-12);
    float delta = gain * lap;
#if _ACUITY_REGIONAL
    [branch] if (gate.x < 1.0)
    {
#if ACUITY_LITE_FAST_BAND && defined(_ACUITY_QUAD)
        // H25 (opt-in): 4 bilinear fetches at (0.125, 1.25) and its 90-degree rotations plus the axis taps, least-squares
        // fitted to the 5x5 band response. 15% faster Lite default; +0.001 to +0.003 LPIPS on sharp content at matched intensity.
        float ring = (_ACUITY_QUAD(0.125, 1.25) + _ACUITY_QUAD(-1.25, 0.125)) + (_ACUITY_QUAD(-0.125, -1.25) + _ACUITY_QUAD(1.25, -0.125));
#define _ACUITY_LITE_HP (0.6112 * c + 0.182525 * ((n + s) + (w + e)) - 0.335325 * ring)
#else
        float axis = ((n + s) + (w + e)) + ((_ACUITY_SAMPLE(0, -2) + _ACUITY_SAMPLE(0, 2)) + (_ACUITY_SAMPLE(-2, 0) + _ACUITY_SAMPLE(2, 0)));
#ifndef _ACUITY_QUAD
        float off = ((_ACUITY_SAMPLE(-1, -1) + _ACUITY_SAMPLE(1, -1)) + (_ACUITY_SAMPLE(-1, 1) + _ACUITY_SAMPLE(1, 1))) +
                    ((_ACUITY_SAMPLE(-2, -1) + _ACUITY_SAMPLE(2, -1)) + (_ACUITY_SAMPLE(-2, 1) + _ACUITY_SAMPLE(2, 1))) +
                    ((_ACUITY_SAMPLE(-1, -2) + _ACUITY_SAMPLE(1, -2)) + (_ACUITY_SAMPLE(-1, 2) + _ACUITY_SAMPLE(1, 2))) +
                    ((_ACUITY_SAMPLE(-2, -2) + _ACUITY_SAMPLE(2, -2)) + (_ACUITY_SAMPLE(-2, 2) + _ACUITY_SAMPLE(2, 2)));
#else
        float off = 4.0 * ((_ACUITY_QUAD(-1.5, -1.5) + _ACUITY_QUAD(1.5, -1.5)) + (_ACUITY_QUAD(-1.5, 1.5) + _ACUITY_QUAD(1.5, 1.5)));
#endif
#define _ACUITY_LITE_HP AcuityBand(c, axis, off)
#endif
        float bandSupport = (edge * edge + 1e-12) / (edge * edge + (settings.z + gate.y) + 1e-12);
        float bandDelta = (_ACUITY_BAND_GAIN / _ACUITY_LITE_GAIN) * settings.x * protect * _ACUITY_LITE_HP * bandSupport;
        delta = delta * gate.x + bandDelta * (1.0 - gate.x);
    }
#endif
    float extra = settings.w * range;
    extra += minimum;
    float limit = (delta > 0.0 ? high - c : c - low) + extra + _ACUITY_EPS;
    float t = delta / limit;
    t *= t;
    float attenuation = rsqrt(sqrt(1.0 + t * t));
    clip = 1.0 - attenuation;
    return delta * attenuation;
}
#endif

// SDR: the luma shift is limited to the RGB cube, so the colour differences (R-Y, B-Y) are kept exactly.
// Compressing chroma toward the target instead desaturated bright and dark saturated edges and scored worse
// on every validation family (research log, phase 5).
float3 AcuityShift(float3 color, float delta)
{
    float high = max(color.r, max(color.g, color.b));
    float low = min(color.r, min(color.g, color.b));
    return saturate(color + clamp(delta, -low, 1.0 - high));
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

// Debug views 3-5: softness gate, regional noise floor (gate.y = (k^2 - 1) noise^2; white = 8 codes), limiter attenuation.
float AcuityDebugValue(float confidence, float2 gate, float clip)
{
#if _ACUITY_REGIONAL
    float noise = saturate(32.0 * sqrt(max(gate.y, 0.0) / (_ACUITY_BAND_NOISE * _ACUITY_BAND_NOISE - 1.0)));
#else
    float noise = 0.0;  // no regional passes (and a constant sqrt(0) warns X4008 in ps_3_0)
#endif
    return DebugView == 3 ? gate.x : DebugView == 4 ? noise : DebugView == 5 ? clip : confidence;
}

float4 AcuityApply(float4 color, float c, float delta, float confidence)
{
    color.rgb = AcuityFinite(color.rgb);
    float4 source = color;
#if BUFFER_COLOR_SPACE == 2
#if X_SCLOG
    float target = clamp(c + delta, 0.0, 1.886233);  // Y = 65504
    float oldRoot = c <= 0.5 ? c / (1.0 - c) : exp2(5.7707802 * (c - 0.5));
    float newRoot = target <= 0.5 ? target / (1.0 - target) : exp2(5.7707802 * (target - 0.5));
#elif X_SCPQ
    float target = clamp(c + delta, 0.0, _SC_CAP);
    float oldRoot = AcuityScRoot(c);
    float newRoot = AcuityScRoot(target);
#elif X_SCPW
    float target = clamp(c + delta, 0.0, 0.96875);  // r = 256: Y = 65536
    float oldRoot = c <= 0.5 ? c / (1.0 - c) : (0.5 / max(1.0 - c, 0.03125)) * (0.5 / max(1.0 - c, 0.03125));
    float newRoot = target <= 0.5 ? target / (1.0 - target) : (0.5 / (1.0 - target)) * (0.5 / (1.0 - target));
#else
    float target = clamp(c + delta, 0.0, 0.996105);
    float oldRoot = X_SCK * c / max(1.0 - c, 0.003895);
    float newRoot = X_SCK * target / (1.0 - target);
#endif
    float shift = (newRoot - oldRoot) * (newRoot + oldRoot);
    float limit = 0.6 * (oldRoot * oldRoot) + 0.018;
    shift = clamp(shift, -limit, limit);
    // Luminance gain (keeps chromaticity; an equal shift of R, G, B pushed channels of saturated colours below 0), at
    // most 2x; the rest of the luminance change (near-black pixels) is added equally to R, G, B (P19).
    float luminance = oldRoot * oldRoot;
    float gain = luminance > 0.0 ? clamp((luminance + shift) / luminance, 0.0, 2.0) : 1.0;
    color.rgb = clamp(color.rgb * gain + max(luminance + shift - gain * luminance, 0.0), -65504.0, 65504.0);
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
#else
    color.rgb = AcuityShift(color.rgb, delta);
#endif
    // Single exit (early returns trigger X4000 in D3DCompile).
    color = abs(delta) < 1e-8 ? source : color;
    // Uniform branch: the debug view costs nothing per pixel when off (normal mode: -9 VGPRs in HQ).
    [branch] if (DebugView > 0)
    {
        float value = DebugView == 1 ? saturate(0.5 + 4.0 * delta) : confidence;
        color = float4(value, value, value, color.a);
    }
    return color;
}

#if _ACUITY_CHROMA
// Chroma term: change of the colour differences C = RGB - luma (lambda x Strength x band high-pass of C,
// limited to C's 3x3 range). C is linear in RGB, so the band high-pass is taken on RGB and the luma of the result is
// removed; the 16 off-axis texels are the means of four 2x2 quadrants, one bilinear fetch each (as the luma band term).
float3 AcuityChroma(int2 pix, float3 center, float threshold)
{
    float3 cc = center - AcuityLuma(center);
    float3 lo = cc, hi = cc, axis = 0.0, slopeX = 0.0, slopeY = 0.0;
    static const int2 ring[8] = { int2(-1, -1), int2(0, -1), int2(1, -1), int2(-1, 0), int2(1, 0), int2(-1, 1), int2(0, 1), int2(1, 1) };
    [unroll] for (int k = 0; k < 8; k++)
    {
        float3 rgb = AcuityFinite(_ACUITY_FETCH(ring[k].x, ring[k].y));
        float3 d = rgb - AcuityLuma(rgb);
        lo = min(lo, d); hi = max(hi, d);
        if (ring[k].x == 0 || ring[k].y == 0) axis += d;
        if (ring[k].y == 0) slopeX += ring[k].x * d;  // e - w
        if (ring[k].x == 0) slopeY += ring[k].y * d;  // s - n
    }
    [unroll] for (int a = 0; a < 4; a++)
    {
        int2 o = a == 0 ? int2(0, -2) : a == 1 ? int2(0, 2) : a == 2 ? int2(-2, 0) : int2(2, 0);
        float3 rgb = AcuityFinite(_ACUITY_FETCH(o.x, o.y));
        axis += rgb - AcuityLuma(rgb);
    }
    float2 size = float2(BUFFER_WIDTH, BUFFER_HEIGHT), base = float2(pix) + 0.5;
    float3 quads = (tex2Dlod(AcuityBackBufferLinear, float4((base + float2(-1.5, -1.5)) / size, 0.0, 0.0)).rgb +
                    tex2Dlod(AcuityBackBufferLinear, float4((base + float2(1.5, -1.5)) / size, 0.0, 0.0)).rgb) +
                   (tex2Dlod(AcuityBackBufferLinear, float4((base + float2(-1.5, 1.5)) / size, 0.0, 0.0)).rgb +
                    tex2Dlod(AcuityBackBufferLinear, float4((base + float2(1.5, 1.5)) / size, 0.0, 0.0)).rgb);
    float3 off = 4.0 * (quads - AcuityLuma(quads));
    float3 band = cc - (_ACUITY_BAND_CENTER * cc + _ACUITY_BAND_AXIS * axis + _ACUITY_BAND_OFF * off);
    // Grain support as the luma term's: edge^2 / (edge^2 + threshold^2), threshold = Grain protection raised to the
    // regional noise floor (the caller's AcuityRegional settings.z), edge = (|e - w| + |s - n|) / 4 of the colour
    // differences, largest channel (P19).
    float3 slope = (abs(slopeX) + abs(slopeY)) * 0.25;
    float edge = max(slope.x, max(slope.y, slope.z));
    float support = (edge * edge + 1e-12) / (edge * edge + threshold * threshold + 1e-12);
    return clamp(cc + (support * _ACUITY_CHROMA_LAMBDA * AcuitySettings().x) * band, lo, hi) - cc;
}
#endif

#if !_ACUITY_CS
float4 AcuityPS(float4 position : SV_Position, float2 uv : TEXCOORD0,
               nointerpolation float4 settings : TEXCOORD1, nointerpolation float minimum : TEXCOORD2) : SV_Target
{
    int2 pix = int2(position.xy);
    float4 color = tex2Dfetch(AcuityBackBuffer, pix);
    float2 gate;
    settings = AcuityRegional(settings, pix, gate);
#if _ACUITY_LITE
    float c = AcuityLuma(color.rgb);
    float clip;
    float delta = AcuityLiteDelta(pix, c, settings, minimum, gate, clip);
    return AcuityApply(color, c, delta, AcuityDebugValue(1.0, gate, clip));
#else
    AcuityProbe probe = AcuityAnalyze(pix, color.rgb, settings, minimum, gate);
#if _ACUITY_CHROMA
    float4 result = AcuityApply(color, probe.center, probe.delta, AcuityDebugValue(probe.confidence, gate, probe.clip));
    float chromaWeight = saturate((AcuityRegionSoftness(pix) - _ACUITY_CHROMA_START) * (1.0 / (_ACUITY_CHROMA_END - _ACUITY_CHROMA_START)));
    [branch] if (chromaWeight > 0.0 && DebugView == 0)
        result.rgb = saturate(result.rgb + chromaWeight * AcuityChroma(pix, AcuityFinite(color.rgb), settings.z));
    return result;
#else
    return AcuityApply(color, probe.center, probe.delta, AcuityDebugValue(probe.confidence, gate, probe.clip));
#endif
#endif
}
#else
// Compute path. Each 16x16 group loads its 20x20 neighbourhood (22x22 in temporal mode) once into shared memory, converts it
// to luma and cue once per texel, computes the horizontal and vertical slope terms once per texel,
// and box-sums them, which reproduces the 18-triplet HQ estimator exactly at a fraction of the work.
#define _ACUITY_GROUP 16
#if _ACUITY_HISTORY && _ACUITY_TANGENT
// Temporal mode: a 3-texel apron, so the history match's 3 px cross reads shared memory (still two fill passes per thread).
#define _ACUITY_APRON 3
#define _ACUITY_SPAN 22
#else
#define _ACUITY_APRON 2
#define _ACUITY_SPAN 20
#endif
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
#if _ACUITY_TANGENT
// The previous history words of the 22x22 tile, loaded once per group: the match reads 17 per pixel with the
// edge-directed terms (bit-exact with per-pixel loads; 4-6% faster temporal on the RTX 5070 in P18).
groupshared uint AcuityTileHistory[_ACUITY_SPAN * _ACUITY_SPAN];
#endif
#endif

groupshared float AcuityTileLuma[_ACUITY_SPAN * _ACUITY_SPAN];
groupshared float AcuityTileCue[_ACUITY_SPAN * _ACUITY_SPAN];
groupshared float2 AcuityTileSlope[_ACUITY_INNER * _ACUITY_INNER];
#if X_DIAGRATIO == 2 || X_DIAGRATIO == 4 || X_DIAGRATIO == 5 || X_DIAGRATIO == 6 || X_DIAGRATIO == 7 || X_DIAGRATIO == 8
groupshared float2 AcuityTileSlopeD[_ACUITY_INNER * _ACUITY_INNER];
#endif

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
    uint word;
    [branch] if (even)
        word = tex2Dfetch(AcuityHistoryWrite1, pix);
    else
        word = tex2Dfetch(AcuityHistoryWrite0, pix);
    return word;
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
    for (uint i = groupIndex; i < uint(_ACUITY_SPAN * _ACUITY_SPAN); i += uint(_ACUITY_GROUP * _ACUITY_GROUP))
    {
        int2 pix = clamp(origin + int2(i % uint(_ACUITY_SPAN), i / uint(_ACUITY_SPAN)), int2(0, 0), _ACUITY_LAST_PIXEL);
        float3 rgb = tex2Dfetch(AcuityBackBuffer, pix).rgb;
#if BUFFER_COLOR_SPACE != 2
        // Identity on UNORM buffers (bit-exact), but 1-4% faster on the compute path on the RTX 5070 (W19).
        rgb = saturate(rgb);
#endif
        AcuityTileLuma[i] = AcuityLuma(rgb);
        AcuityTileCue[i] = AcuityCue(rgb);
#if _ACUITY_HISTORY && _ACUITY_TANGENT
        AcuityTileHistory[i] = AcuityLoadHistory(pix, (AcuityFrame & 1u) == 0u);
#endif
    }
    barrier();
#if _ACUITY_SPARSE
    // The sparse estimator reads its ten triplets directly from shared luma.
#else
    for (uint j = groupIndex; j < uint(_ACUITY_INNER * _ACUITY_INNER); j += uint(_ACUITY_GROUP * _ACUITY_GROUP))
    {
        int k = int(j / uint(_ACUITY_INNER) + uint(_ACUITY_APRON - 1)) * _ACUITY_SPAN + int(j % uint(_ACUITY_INNER) + uint(_ACUITY_APRON - 1));
        float q = AcuityTileCue[k];
        AcuityTileSlope[j] = AcuityOverlap(AcuityTileCue[k - 1], q, AcuityTileCue[k + 1]) +
                             AcuityOverlap(AcuityTileCue[k - _ACUITY_SPAN], q, AcuityTileCue[k + _ACUITY_SPAN]);
#if X_DIAGRATIO == 2 || X_DIAGRATIO == 4 || X_DIAGRATIO == 5 || X_DIAGRATIO == 6 || X_DIAGRATIO == 7 || X_DIAGRATIO == 8
        AcuityTileSlopeD[j] = AcuityOverlap(AcuityTileCue[k - _ACUITY_SPAN - 1], q, AcuityTileCue[k + _ACUITY_SPAN + 1]) +
                              AcuityOverlap(AcuityTileCue[k - _ACUITY_SPAN + 1], q, AcuityTileCue[k + _ACUITY_SPAN - 1]);
#endif
    }
    barrier();
#endif

    int2 pix = int2(dispatchID.xy);
    if (pix.x > _ACUITY_LAST_PIXEL.x || pix.y > _ACUITY_LAST_PIXEL.y)
        return;
    int k = (int(threadID.y) + _ACUITY_APRON) * _ACUITY_SPAN + int(threadID.x) + _ACUITY_APRON;
    float c = AcuityTileLuma[k];
    float cohArg = 0.0;  // research (P21 L2): structure-tensor coherence for the limiter (set by C3)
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
    float allowRatio = ratio;
    float signal = 0.05 * evidence.x;
#else
    int o = (int(threadID.y) + 1) * _ACUITY_INNER + int(threadID.x) + 1;
    float2 evidence = (AcuityTileSlope[o - _ACUITY_INNER - 1] + AcuityTileSlope[o - _ACUITY_INNER] + AcuityTileSlope[o - _ACUITY_INNER + 1]) +
                      (AcuityTileSlope[o - 1] + AcuityTileSlope[o] + AcuityTileSlope[o + 1]) +
                      (AcuityTileSlope[o + _ACUITY_INNER - 1] + AcuityTileSlope[o + _ACUITY_INNER] + AcuityTileSlope[o + _ACUITY_INNER + 1]);
#if X_DIAGRATIO == 2 || X_DIAGRATIO == 4 || X_DIAGRATIO == 5 || X_DIAGRATIO == 6 || X_DIAGRATIO == 7 || X_DIAGRATIO == 8
    // research (P21 D2, compute path): the diagonal family over the same 3x3 block; the smoother-reading family wins
    float2 diagonal = (AcuityTileSlopeD[o - _ACUITY_INNER - 1] + AcuityTileSlopeD[o - _ACUITY_INNER] + AcuityTileSlopeD[o - _ACUITY_INNER + 1]) +
                      (AcuityTileSlopeD[o - 1] + AcuityTileSlopeD[o] + AcuityTileSlopeD[o + 1]) +
                      (AcuityTileSlopeD[o + _ACUITY_INNER - 1] + AcuityTileSlopeD[o + _ACUITY_INNER] + AcuityTileSlopeD[o + _ACUITY_INNER + 1]);
#if X_ALLOWAX
    float axisRatio = 2.0 * evidence.x / (evidence.y + 9.0 * _ACUITY_EPS);
#endif
#if X_DIAGRATIO == 4
    evidence = 0.5 * (evidence + (diagonal.x * evidence.y > evidence.x * diagonal.y ? diagonal : evidence));
#elif X_DIAGRATIO == 6
    evidence = diagonal.x * evidence.y > (1.0 + X_DIAGMARGIN * 0.01) * evidence.x * diagonal.y ? diagonal : evidence;
#elif X_DIAGRATIO == 8
    {
        // research (P21 C3): rotation-consistent ratio on coherent structure. Across structure with normal angle a the
        // axis triplets step cos a px (oblique reads smoother) while the diagonal triplets read axis structure exactly
        // (step 1) and 45 deg structure at sqrt 2. Weight of the diagonal family fitted on sinusoids (0.10-0.22 c/px)
        // and blurred edges (sigma 0.8-2.5) to reproduce the 0 deg ratio: 0.97 / 0.89 / 0.74 / 0.54 / 0.46 at 5 / 20 /
        // 30 / 40 / 45 deg, ~ 1 - 0.54 sin^4 2a (worst error 0.17 -> 0.03). Scaled by coherence: noise keeps P20's ratio.
        float3 orient = AcuityTangentFrame(pix);
        float s2a = 2.0 * orient.x * orient.y;
        s2a *= s2a;
        float wdiag = saturate(orient.z) * (1.0 - 0.54 * s2a * s2a);
        cohArg = saturate(orient.z);
        float rAxis = 2.0 * evidence.x / (evidence.y + 9.0 * _ACUITY_EPS);
        float rDiag = 2.0 * diagonal.x / (diagonal.y + 9.0 * _ACUITY_EPS);
        float rIso = lerp(rAxis, rDiag, wdiag);
#if X_COHR && !X_COHRSUP
        // research (P21 C4): edge-vs-texture separation from coherence for every orientation (the axis-only ratio
        // gave it to oblique edges only): lower the threshold on coherent structure by X_COHR (0.01 ratio units).
        rIso += (X_COHR * 0.01) * saturate(orient.z);
#endif
        evidence = float2(0.5 * rIso * (evidence.y + 9.0 * _ACUITY_EPS), evidence.y);
    }
#elif X_DIAGRATIO == 7
    {
        // research (P21 D7): D2, except at strict 3x3 extrema (isolated impulses, grain peaks), which keep the axis family
        float hi8 = max(max(max(n, s), max(w, e)), max(max(nw, ne), max(sw, se)));
        float lo8 = min(min(min(n, s), min(w, e)), min(min(nw, ne), min(sw, se)));
        bool isolated = c > hi8 || c < lo8;
        evidence = (!isolated && diagonal.x * evidence.y > evidence.x * diagonal.y) ? diagonal : evidence;
    }
#elif X_DIAGRATIO == 5
    {
        // research (P21 D5): blend toward the diagonal family by the local orientation (structure tensor): weight =
        // coherence x |sin 2a|, 0 on noise and on axis-aligned structure, 1 on coherent 45-degree structure.
        float3 orient = AcuityTangentFrame(pix);
        float wdiag = saturate(orient.z) * abs(2.0 * orient.x * orient.y);
        evidence = lerp(evidence, diagonal, wdiag);
    }
#else
    evidence = diagonal.x * evidence.y > evidence.x * diagonal.y ? diagonal : evidence;
#endif
#endif
    float ratio = 2.0 * evidence.x / (evidence.y + 9.0 * _ACUITY_EPS);
#if X_ALLOWAX
    // research (P21 C5): the peak allowance keeps P20's axis-only confidence (overshoot control calibrated on it)
    float allowRatio = axisRatio;
#else
    float allowRatio = ratio;
#endif
    float signal = 0.0;
#endif
    float2 gate;
    float4 local = AcuityRegional(settings, pix, gate);
#if _ACUITY_TANGENT
    // Edge-directed terms (P18: the same pre-pass and per-pixel terms as the pixel path, so the correction that
    // enters the history already holds them).
    float3 frame = AcuityTangentFrame(pix);
    float2 tangentDetail = AcuityTangentDetailTerm(pix, frame);
#else
    float2 tangentDetail = 0.0;
#endif
    float band = 0.0;
#if X_M1Q
    [branch] if (gate.x < 1.0 || gate.y > _M1Q_Y0)
#else
    [branch] if (gate.x < 1.0)
#endif
    {
#if _ACUITY_TANGENT
        float top = max(max(c, max(max(n, s), max(w, e))), max(max(nw, ne), max(sw, se)));
        float bottom = min(min(c, min(min(n, s), min(w, e))), min(min(nw, ne), min(sw, se)));
        band = AcuityEdgeBand(pix, frame, c, top, bottom);
#else
        const int r = _ACUITY_SPAN;
        float axis = ((n + s) + (w + e)) + ((nn + ss) + (ww + ee));
        float off = ((nw + ne) + (sw + se)) +
                    ((AcuityTileLuma[k - r - 2] + AcuityTileLuma[k - r + 2]) + (AcuityTileLuma[k + r - 2] + AcuityTileLuma[k + r + 2])) +
                    ((AcuityTileLuma[k - 2 * r - 1] + AcuityTileLuma[k - 2 * r + 1]) + (AcuityTileLuma[k + 2 * r - 1] + AcuityTileLuma[k + 2 * r + 1])) +
                    ((AcuityTileLuma[k - 2 * r - 2] + AcuityTileLuma[k - 2 * r + 2]) + (AcuityTileLuma[k + 2 * r - 2] + AcuityTileLuma[k + 2 * r + 2]));
        band = AcuityBand(c, axis, off);
#endif
    }
    AcuityProbe probe = AcuityResolve(c, n, s, w, e, nw, ne, sw, se, nn, ss, ww, ee, ratio, allowRatio, cohArg, signal, local, AcuityMinimum(), band, gate, tangentDetail);
    float delta = probe.delta;
    uint still = 0u;  // research (P21 T10): consecutive still frames, 0-3, in the low 2 bits of the stored correction

#if _ACUITY_HISTORY
    bool even = (AcuityFrame & 1u) == 0u;
    uint expected = AcuityFrameTag(AcuityFrame - 1u, key);
    [branch] if (TemporalStability > 0.0 && settings.x > 0.0 && DebugView < 2 &&
                 AcuityPreviousTag != 0u && AcuityPreviousTag == expected)
    {
#if _ACUITY_TANGENT
        uint word = AcuityTileHistory[k];
        float change = abs(probe.center - f16tof32(word & 65535u));
        float4 previous = float4(f16tof32(AcuityTileHistory[k - _ACUITY_SPAN] & 65535u), f16tof32(AcuityTileHistory[k + _ACUITY_SPAN] & 65535u),
                                 f16tof32(AcuityTileHistory[k - 1] & 65535u), f16tof32(AcuityTileHistory[k + 1] & 65535u));
        float4 difference = abs(previous - probe.cross);
        change = max(change, max(max(difference.x, difference.y), max(difference.z, difference.w)));
        // The edge-directed terms read up to 4 px away (tangent taps at +-3 px on the pre-pass), so a luma change on
        // the 2 px cross also means the correction changed: test it too (halves disocclusion trails). P19: also the
        // 1 px diagonals and the 3 px cross (from the back buffer and the history, beyond the tile apron); without
        // them a change there (a moving particle, a thin line) left the previous correction in place.
        float4 previous2 = float4(f16tof32(AcuityTileHistory[k - 2 * _ACUITY_SPAN] & 65535u), f16tof32(AcuityTileHistory[k + 2 * _ACUITY_SPAN] & 65535u),
                                  f16tof32(AcuityTileHistory[k - 2] & 65535u), f16tof32(AcuityTileHistory[k + 2] & 65535u));
        float4 difference2 = abs(previous2 - float4(nn, ss, ww, ee));
        change = max(change, max(max(difference2.x, difference2.y), max(difference2.z, difference2.w)));
        float4 previousD = float4(f16tof32(AcuityTileHistory[k - _ACUITY_SPAN - 1] & 65535u), f16tof32(AcuityTileHistory[k - _ACUITY_SPAN + 1] & 65535u),
                                  f16tof32(AcuityTileHistory[k + _ACUITY_SPAN - 1] & 65535u), f16tof32(AcuityTileHistory[k + _ACUITY_SPAN + 1] & 65535u));
        float4 differenceD = abs(previousD - float4(nw, ne, sw, se));
        change = max(change, max(max(differenceD.x, differenceD.y), max(differenceD.z, differenceD.w)));
        // From the 3-texel tile apron (P20; P19 fetched these 8 values from the textures).
        float4 now3 = float4(AcuityTileLuma[k - 3 * _ACUITY_SPAN], AcuityTileLuma[k + 3 * _ACUITY_SPAN], AcuityTileLuma[k - 3], AcuityTileLuma[k + 3]);
        float4 previous3 = float4(f16tof32(AcuityTileHistory[k - 3 * _ACUITY_SPAN] & 65535u), f16tof32(AcuityTileHistory[k + 3 * _ACUITY_SPAN] & 65535u),
                                  f16tof32(AcuityTileHistory[k - 3] & 65535u), f16tof32(AcuityTileHistory[k + 3] & 65535u));
        float4 difference3 = abs(previous3 - now3);
        change = max(change, max(max(difference3.x, difference3.y), max(difference3.z, difference3.w)));
#if X_MOTION
        // research (P21 T8): coherent-motion signature. A subpixel pan changes the luma by about v . grad, below the
        // magnitude tolerance on most structure, so the stale correction trails. Least-squares (Lucas-Kanade) velocity
        // from the temporal differences and gradients at the centre and 1 px cross; residual shimmer and noise do not
        // align with the gradient and give a small regularised velocity.
        float2 g0 = 0.5 * float2(e - w, s - n), gN = 0.5 * float2(ne - nw, c - nn), gS = 0.5 * float2(se - sw, ss - c);
        float2 gW = 0.5 * float2(c - ww, sw - nw), gE = 0.5 * float2(ee - c, se - ne);
        float t0 = c - f16tof32(word & 65535u);
        float4 tc = probe.cross - previous;
        float2 m = float2(dot(g0, g0) + dot(gN, gN) + dot(gS, gS) + dot(gW, gW) + dot(gE, gE),
                          g0.x * g0.y + gN.x * gN.y + gS.x * gS.y + gW.x * gW.y + gE.x * gE.y);
        float sxx = g0.x * g0.x + gN.x * gN.x + gS.x * gS.x + gW.x * gW.x + gE.x * gE.x;
        float syy = m.x - sxx;
        float2 bt = g0 * t0 + gN * tc.x + gS * tc.y + gW * tc.z + gE * tc.w;
        float reg = 1e-6 + 0.05 * m.x;  // ridge: noise-level gradients give no velocity
        float det = (sxx + reg) * (syy + reg) - m.y * m.y;
        float2 vel = -float2((syy + reg) * bt.x - m.y * bt.y, (sxx + reg) * bt.y - m.y * bt.x) / max(det, 1e-12);
        float motionMatch = saturate(1.0 - (length(vel) - X_MV0 * 0.01) / (X_MV1 * 0.01));
#if X_MEXPL
        // research (P21 T8b): count it as motion only where one shift explains the temporal change (a pan does;
        // reconstruction flicker and residual jitter do not): explained share 1 - |t + g.v|^2 / |t|^2.
        float r0 = t0 + dot(g0, vel), rN = tc.x + dot(gN, vel), rS = tc.y + dot(gS, vel), rW = tc.z + dot(gW, vel), rE = tc.w + dot(gE, vel);
        float tt = t0 * t0 + dot(tc, tc);
        float explained = saturate(1.0 - (r0 * r0 + rN * rN + rS * rS + rW * rW + rE * rE) / max(tt, 1e-10));
        motionMatch = lerp(1.0, motionMatch, saturate((explained - X_MEXPL0 * 0.01) / (X_MEXPL1 * 0.01)));
#endif
#endif
#else
        uint word = AcuityLoadHistory(pix, even);
        float change = abs(probe.center - f16tof32(word & 65535u));
        float4 previous = float4(AcuityLoadLuma(pix + int2(0, -1), even), AcuityLoadLuma(pix + int2(0, 1), even),
                                 AcuityLoadLuma(pix + int2(-1, 0), even), AcuityLoadLuma(pix + int2(1, 0), even));
        float4 difference = abs(previous - probe.cross);
        change = max(change, max(max(difference.x, difference.y), max(difference.z, difference.w)));
#endif
        float tolerance = min(0.002 + 0.35 * probe.contrast, 0.07);
#if X_NOISETOL
        tolerance += (X_NOISETOL * 0.01) * sqrt(max(gate.y, 0.0));
#endif
        float match = saturate(1.0 - change / tolerance);
#if X_STILLCNT
        // research (P21 T10): per-pixel persistence. A subpixel pan or disocclusion keeps the luma change above a
        // fraction of the tolerance for several frames; a converged still pixel does not.
#if X_STILLCNT == 1
        still = change < (X_STILLT * 0.01) * tolerance ? min(((word >> 16u) & 3u) + 1u, 3u) : 0u;
#else
        // research (P21 T10b): temporal sign coherence. A pan moves the centre luma the same way every frame; shimmer
        // and TAAU residue flip. Bits: [2] last direction, [1:0] run of same-direction changes above X_STILLT % of
        // the tolerance. The stretch is removed once the run reaches X_RUN.
        float step0 = probe.center - f16tof32(word & 65535u);
        uint lastUp = (word >> 18u) & 1u, run = (word >> 16u) & 3u;
        uint up = step0 > 0.0 ? 1u : 0u;
        bool moved = abs(step0) > (X_STILLT * 0.01) * tolerance;
        run = moved ? (up == lastUp ? min(run + 1u, 3u) : 1u) : 0u;
        still = (up << 2u) | run;
#endif
#endif
#if X_MOTION && _ACUITY_TANGENT
        match *= motionMatch;
#endif
        float halfLife = 70.77 * saturate(TemporalStability) * match;
#if X_CONFSTAB
        // research (P21 T4): longer half-life (and pull radius) where the slope-overlap confidence is low (fine
        // pattern / aliasing, where still-camera shimmer originates), unchanged on confident blurred structure.
        float unsure = 1.0 + (X_CONFSTAB * 0.01) * (1.0 - probe.confidence);
#if X_CONFMATCH == 1
        // research (P21 T6): stretch only where the neighbourhood matches well (match^2), not on disocclusions
        unsure = 1.0 + (unsure - 1.0) * match * match;
#elif X_CONFMATCH == 2
        unsure = 1.0 + (unsure - 1.0) * saturate(2.0 * match - 1.0);
#endif
#if X_STILLCNT == 1
        unsure = 1.0 + (unsure - 1.0) * (float(still) * (1.0 / 3.0));
#elif X_STILLCNT == 2
        unsure = (still & 3u) >= X_RUN ? 1.0 : unsure;
#endif
        halfLife *= unsure;
#endif
        float weight = exp2(-clamp(AcuityFrameMS, 1.0, 160.0) / max(halfLife, 1e-3));
        float radius = min(0.0015 + 0.16 * probe.contrast, 0.032);
#if X_NOISERAD
        radius += (X_NOISERAD * 0.01) * sqrt(max(gate.y, 0.0));
#endif
#if X_STILLCNT
        float history = f16tof32((word >> 16u) & _XMASK);
#else
        float history = f16tof32(word >> 16u);
#endif
        // P20: a correction that grows with the same sign is taken as it is. After the camera stops, temporal upscalers
        // keep resolving detail for about 15 frames and the correction grows; blending toward the smaller history made
        // the image up to 13% softer for that time. Shrinking and sign-changing corrections are blended as before.
        bool grows = history * delta > 0.0 && abs(history) < abs(delta);
#if X_GMODE == 0
        weight = grows ? 0.0 : weight;
#elif X_GMODE == 1
        // research (P21 T1): innovation gate: growth within X_GTAU % of the radius is smoothed (noise), larger growth followed
        weight = grows ? weight * saturate(1.0 - (abs(delta) - abs(history)) / (X_GTAU * 0.01 * radius)) : weight;
#elif X_GMODE == 2
        // research (P21 T2): slew limit: growth followed up to X_GSTEP % of the radius per frame
        if (grows && abs(history) <= 1.0)
            delta = sign(delta) * min(abs(delta), abs(history) + X_GSTEP * 0.01 * radius);
        weight = grows ? 0.0 : weight;
#elif X_GMODE == 3
        // research (P21 T7): frame-rate-consistent growth. The asymmetric rule settles at an expectile of the per-frame
        // corrections set by the ratio of the up and down step sizes; P20's up step is 1 at every rate while the down
        // step shrinks with the frame time, so the bias grows with frame rate (W29). Keep the ratio of the reference
        // frame time X_GREFMS (0.01 ms): up step = (1 - weight) / (1 - weight at the reference), at most 1.
        float upStep = saturate((1.0 - weight) / max(1.0 - exp2(-(X_GREFMS * 0.01) / max(halfLife, 1e-3)), 1e-6));
        weight = grows ? 1.0 - upStep : weight;
#elif X_GMODE == 4
        // research (P21 T11c): growth within X_GTAU % of the regional noise floor is blended (grain), larger growth followed
        weight = grows ? weight * saturate(1.0 - (abs(delta) - abs(history)) / max(X_GTAU * 0.01 * sqrt(max(gate.y, 0.0)), 1e-6)) : weight;
#endif
        // research (P21 T3): radius of the pull on a shrinking same-sign correction (X_SHRINKR %), sign changes (X_FLIPR %)
        bool flips = history * delta < 0.0;
        radius *= grows ? 1.0 : (flips ? X_FLIPR * 0.01 : X_SHRINKR * 0.01);
#if X_CONFSTAB && X_CONFRAD
        radius *= unsure;
#endif
        if (abs(history) <= 1.0)
            delta = clamp(delta + weight * clamp(history - delta, -radius, radius), -probe.lower, probe.upper);
    }
#endif
    float value = delta;
    [branch] if (DebugView >= 2)  // uniform branch: the debug value costs nothing when off
        value = AcuityDebugValue(probe.confidence, gate, probe.clip);
#if X_STILLCNT
    uint state = (((f32tof16(value) & _XMASK) | still) << 16u) | f32tof16(probe.center);
#else
    uint state = (f32tof16(value) << 16u) | f32tof16(probe.center);
#endif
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
#if X_STILLCNT
    float value = f16tof32((state >> 16u) & _XMASK);
#else
    float value = f16tof32(state >> 16u);
#endif
#if X_FPSNORM
    // research (P22 T12): W29 normalisation. Still-camera intensity over the spatial output grows about 2.1% per frame-rate
    // doubling (P21 A6b); scale the applied correction to the 60 fps level (history dynamics unchanged).
    [branch] if (DebugView == 0)
        value *= rcp(1.0 + (X_FPSNORM * 0.001) * log2(16.67 / clamp(AcuityFrameMS, 1.0, 160.0)));
#endif
    float4 color = tex2Dfetch(AcuityBackBuffer, pix);
#if _ACUITY_CHROMA
    // The chroma term is spatial and added after the luma correction, as in the pixel path.
    float4 result = AcuityApply(color, AcuityLuma(color.rgb), value, value);
    float chromaWeight = saturate((AcuityRegionSoftness(pix) - _ACUITY_CHROMA_START) * (1.0 / (_ACUITY_CHROMA_END - _ACUITY_CHROMA_START)));
    [branch] if (chromaWeight > 0.0 && DebugView == 0)
    {
        float2 unusedGate;
        float threshold = AcuityRegional(AcuitySettings(), pix, unusedGate).z;
        result.rgb = saturate(result.rgb + chromaWeight * AcuityChroma(pix, AcuityFinite(color.rgb), threshold));
    }
    return result;
#else
    return AcuityApply(color, AcuityLuma(color.rgb), value, value);
#endif
}
#endif

technique Acuity <
    ui_label = "Acuity Sharpen";
    ui_tooltip = "Local detail restoration. Place after anti-aliasing and upscaling.";
>
{
#if ACUITY_ADAPTIVE
    pass Blocks
    {
        VertexShader = AcuityStatsVS;
        PixelShader = AcuityBlockPS;
        RenderTarget = AcuityBlockTex;
    }
    pass Cells
    {
        VertexShader = AcuityStatsVS;
        PixelShader = AcuityCellPS;
        RenderTarget = AcuityCellTex;
    }
    pass Scale
    {
        VertexShader = AcuityStatsVS;
        PixelShader = AcuityScalePS;
        RenderTarget = AcuityScaleTex;
    }
#endif
#if _ACUITY_TANGENT
    pass Gradient
    {
        VertexShader = AcuityStatsVS;
        PixelShader = AcuityGradientPS;
        RenderTarget = AcuityGradientTex;
    }
#endif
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
