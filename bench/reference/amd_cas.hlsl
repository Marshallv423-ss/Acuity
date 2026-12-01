// Calls the AMD SDK directly. The harness supplies an sRGB SRV and RTV.
#define A_GPU 1
#define A_HLSL 1
#include "../ext/cas/ffx-cas/ffx_a.h"

Texture2D<float4> Source : register(t0);
cbuffer Parameters : register(b0)
{
    float Sharpness;
    int Width;
    int Height;
};

AF3 CasLoad(ASU2 p)
{
    return Source.Load(int3(clamp(p, int2(0, 0), int2(Width - 1, Height - 1)), 0)).rgb;
}

void CasInput(inout AF1 r, inout AF1 g, inout AF1 b) {}

#include "../ext/cas/ffx-cas/ffx_cas.h"

float4 main(float4 position : SV_Position) : SV_Target
{
    AU4 c0, c1;
    CasSetup(c0, c1, Sharpness, Width, Height, Width, Height);
    float3 rgb;
    CasFilter(rgb.r, rgb.g, rgb.b, uint2(position.xy), c0, c1, true);
    return float4(rgb, Source.Load(int3(int2(position.xy), 0)).a);
}
