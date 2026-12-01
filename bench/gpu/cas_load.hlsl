Texture2D g_tex : register(t0); SamplerState g_point : register(s0);
cbuffer CB : register(b0) { float Contrast; float Sharpening; float _p; int _i; };
static int2 g_p; static int2 g_m;
#define T(x,y) g_tex.Load(int3(clamp(g_p + int2(x,y), int2(0,0), g_m), 0)).rgb
float4 main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { uint w_, h_; g_tex.GetDimensions(w_, h_); g_m = int2(w_, h_) - 1; g_p = int2(pos.xy);
  float3 a=T(-1,-1), b=T(0,-1), c=T(1,-1), d=T(-1,0), e=T(0,0), f=T(1,0), g=T(-1,1), h=T(0,1), i=T(1,1);
  float3 mnRGB = min(min(min(d, e), min(f, b)), h); float3 mnRGB2 = min(mnRGB, min(min(a, c), min(g, i))); mnRGB += mnRGB2;
  float3 mxRGB = max(max(max(d, e), max(f, b)), h); float3 mxRGB2 = max(mxRGB, max(max(a, c), max(g, i))); mxRGB += mxRGB2;
  float3 ampRGB = rsqrt(saturate(min(mnRGB, 2.0 - mxRGB) * rcp(mxRGB)));
  float peak = -3.0 * Contrast + 8.0; float3 wRGB = -rcp(ampRGB * peak);
  float3 rcpWeightRGB = rcp(4.0 * wRGB + 1.0); float3 window = (b + d) + (f + h);
  float3 o = saturate((window * wRGB + e) * rcpWeightRGB);
  return float4(lerp(e, o, Sharpening), 1.0); }
