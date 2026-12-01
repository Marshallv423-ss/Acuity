Texture2D g_tex : register(t0); SamplerState g_point : register(s0);
cbuffer CB : register(b0) { float Stops; float _a; float _b; int Denoise; };
static int2 g_p; static int2 g_m;
#define T(x,y) g_tex.Load(int3(clamp(g_p + int2(x,y), int2(0,0), g_m), 0)).rgb
float4 main(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target { uint w_, h_; g_tex.GetDimensions(w_, h_); g_m = int2(w_, h_) - 1; g_p = int2(pos.xy);
  float3 b=T(0,-1), d=T(-1,0), e=T(0,0), f=T(1,0), h=T(0,1);
  float bL=b.b*0.5+(b.r*0.5+b.g), dL=d.b*0.5+(d.r*0.5+d.g), eL=e.b*0.5+(e.r*0.5+e.g), fL=f.b*0.5+(f.r*0.5+f.g), hL=h.b*0.5+(h.r*0.5+h.g);
  float nz=0.25*bL+0.25*dL+0.25*fL+0.25*hL-eL;
  nz=saturate(abs(nz)*rcp(max(max(max(bL,dL),max(eL,fL)),hL)-min(min(min(bL,dL),min(eL,fL)),hL))); nz=-0.5*nz+1.0;
  float3 mn4=min(min(b,d),min(f,h)), mx4=max(max(b,d),max(f,h));
  float3 hitMin=min(mn4,e)*rcp(4.0*mx4), hitMax=(1.0-max(mx4,e))*rcp(4.0*mn4-4.0);
  float3 lobeC=max(-hitMin,hitMax); float lobe=max(-(0.25-1.0/16.0),min(max(max(lobeC.r,lobeC.g),lobeC.b),0.0))*exp2(-Stops);
  if (Denoise) lobe*=nz;
  float rcpL=rcp(4.0*lobe+1.0);
  return float4((lobe*(b+d+h+f)+e)*rcpL, 1.0); }
