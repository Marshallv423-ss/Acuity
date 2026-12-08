// Minimal D3D11 full-screen pixel-shader runner for validating/timing ReShade-style post shaders.
// usage: gpurun <ps.hlsl> <in.f32> <W> <H> <out.f32> <c0> <c1> <c2> <i3>      (run once, write float RGBA output)
//        gpurun <ps.hlsl> --time <W> <H> <iters> <c0> <c1> <c2> <i3>           (GPU time per full-screen pass)
#define NOMINMAX
#include <d3d11.h>
#include <d3dcompiler.h>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <cmath>
#include "../ext/nis/NIS/NIS_Config.h"
#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "d3dcompiler.lib")

static const char* kVS =
    "void main(uint id : SV_VertexID, out float4 pos : SV_Position, out float2 uv : TEXCOORD) {"
    " uv.x = (id == 2) ? 2.0 : 0.0; uv.y = (id == 1) ? 2.0 : 0.0;"
    " pos = float4(uv * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0); }";

#define CHECK(x) do { HRESULT hr_ = (x); if (FAILED(hr_)) { fprintf(stderr, "FAILED %s (0x%08lx) line %d\n", #x, (unsigned long)hr_, __LINE__); exit(1); } } while (0)

int main(int argc, char** argv) {
    if (argc < 10) { fprintf(stderr, "bad args\n"); return 2; }
    bool timing = strcmp(argv[2], "--time") == 0;
    int W = atoi(argv[3]), H = atoi(argv[4]);
    int iters = timing ? atoi(argv[5]) : 1;
    if (W <= 0 || H <= 0 || iters <= 0) {
        fprintf(stderr, "invalid dimensions or iteration count\n");
        return 2;
    }
    const char* nisSharpness = getenv("GPURUN_NIS_SHARPNESS");
    const char* prepassPath = getenv("GPURUN_PREPASS");
    const char* storePath = getenv("GPURUN_LEGACY_STORE");
    const char* temporalPath = getenv("GPURUN_ACUITY_CS");
    const char* updatesPath = getenv("GPURUN_CB_UPDATES");
    const char* timedInput = getenv("GPURUN_TIMING_INPUT");
    // Acuity regional statistics: HLSL file with entries block_main (RGBA32F, (W+7)/8), cell_main (RG32F, 1/8 of
    // the block size) and scale_main (RG32F, cell size), bound at t1 (blocks, cell pass), t2 (cells, scale pass)
    // and t3 (scale, main PS and CS); temporal history then moves to t4/t5.
    // GPURUN_STATS_PASSES=2 (ACUITY_ADAPTIVE=1): no scale pass; the cells texture is bound at t2 for the main
    // PS and CS and history moves to t3/t4.
    const char* statsPath = getenv("GPURUN_STATS");
    const int statsPasses = getenv("GPURUN_STATS_PASSES") ? atoi(getenv("GPURUN_STATS_PASSES")) : 3;
    bool srgb = getenv("GPURUN_SRGB") != nullptr;
    bool linearSampler = getenv("GPURUN_LINEAR") != nullptr;
    bool compute = nisSharpness != nullptr;
    bool temporal = temporalPath != nullptr;
    int frameCount = 1;
    if (const char* frames = getenv("GPURUN_FRAMES")) frameCount = atoi(frames);
    int csGroup = 8;  // Acuity compute workgroup edge (Codex temporal: 8; shared-memory path: 16)
    if (const char* group = getenv("GPURUN_CS_GROUP")) csGroup = atoi(group);
    if ((compute && (prepassPath || srgb || temporal)) || (getenv("GPURUN_FLOAT_INPUT") && srgb) ||
        (temporal && (prepassPath || srgb)) || (storePath && !prepassPath) || frameCount < 1 ||
        (frameCount > 1 && (timing || (!temporal && !storePath && !statsPath) || !updatesPath))) {
        fprintf(stderr, "incompatible render options\n");
        return 2;
    }
    // constant buffer: argv[6..] in declaration order; "iN" = int N, otherwise float
    union U32 { float f; int i; } cbv[16] = {};
    int ncb = 0;
    for (int a = 6; a < argc && ncb < 16; ++a, ++ncb) {
        if (argv[a][0] == 'i') cbv[ncb].i = atoi(argv[a] + 1);
        else cbv[ncb].f = (float)atof(argv[a]);
    }
    auto& cb = cbv;

    ID3D11Device* dev; ID3D11DeviceContext* ctx; D3D_FEATURE_LEVEL fl = D3D_FEATURE_LEVEL_11_0;
    CHECK(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, &fl, 1, D3D11_SDK_VERSION, &dev, nullptr, &ctx));

    ID3DBlob *vsb, *psb, *err = nullptr;
    wchar_t wpath[1024]; mbstowcs(wpath, argv[1], 1024);
    if (const char* effectVS = getenv("GPURUN_EFFECT_VS")) {
        // Use the effect's own ReShade-generated vertex shader (e.g. F__AcuityVS) from the pixel-shader file.
        if (FAILED(D3DCompileFromFile(wpath, nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE, effectVS, "vs_5_0",
                                      D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &vsb, &err))) {
            fprintf(stderr, "VS compile error:\n%s\n", err ? (char*)err->GetBufferPointer() : "?"); return 1;
        }
    } else {
        CHECK(D3DCompile(kVS, strlen(kVS), "vs", nullptr, nullptr, "main", "vs_5_0", 0, 0, &vsb, nullptr));
    }
    const D3D_SHADER_MACRO nisDefines[] = {
        { "NIS_SCALER", "0" }, { "NIS_THREAD_GROUP_SIZE", "128" }, { nullptr, nullptr }
    };
    if (FAILED(D3DCompileFromFile(wpath, compute ? nisDefines : nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE,
            "main", compute ? "cs_5_0" : "ps_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &psb, &err))) {
        fprintf(stderr, "Shader compile error:\n%s\n", err ? (char*)err->GetBufferPointer() : "?"); return 1;
    }
    ID3D11VertexShader* vs;
    ID3D11PixelShader* ps = nullptr;
    ID3D11PixelShader* prepass = nullptr;
    ID3D11PixelShader* store = nullptr;
    ID3D11ComputeShader* cs = nullptr;
    CHECK(dev->CreateVertexShader(vsb->GetBufferPointer(), vsb->GetBufferSize(), nullptr, &vs));
    if (compute) {
        CHECK(dev->CreateComputeShader(psb->GetBufferPointer(), psb->GetBufferSize(), nullptr, &cs));
    } else {
        CHECK(dev->CreatePixelShader(psb->GetBufferPointer(), psb->GetBufferSize(), nullptr, &ps));
    }
    if (prepassPath) {
        mbstowcs(wpath, prepassPath, 1024);
        ID3DBlob* code;
        if (FAILED(D3DCompileFromFile(wpath, nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE,
                "main", "ps_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &err))) {
            fprintf(stderr, "Prepass compile error:\n%s\n", err ? (char*)err->GetBufferPointer() : "?");
            return 1;
        }
        CHECK(dev->CreatePixelShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &prepass));
    }
    if (storePath) {
        mbstowcs(wpath, storePath, 1024);
        ID3DBlob* code;
        if (FAILED(D3DCompileFromFile(wpath, nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE,
                "main", "ps_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &err))) {
            fprintf(stderr, "History store compile error:\n%s\n", err ? (char*)err->GetBufferPointer() : "?");
            return 1;
        }
        CHECK(dev->CreatePixelShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &store));
    }
    ID3D11PixelShader* blockPs = nullptr;
    ID3D11PixelShader* cellPs = nullptr;
    ID3D11PixelShader* scalePs = nullptr;
    if (statsPath) {
        mbstowcs(wpath, statsPath, 1024);
        const char* entries[3] = { "block_main", "cell_main", "scale_main" };
        ID3D11PixelShader** targets[3] = { &blockPs, &cellPs, &scalePs };
        for (int i = 0; i < statsPasses; ++i) {
            ID3DBlob* code;
            if (FAILED(D3DCompileFromFile(wpath, nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE,
                    entries[i], "ps_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &err))) {
                fprintf(stderr, "Stats compile error:\n%s\n", err ? (char*)err->GetBufferPointer() : "?");
                return 1;
            }
            CHECK(dev->CreatePixelShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, targets[i]));
        }
    }
    if (temporal) {
        mbstowcs(wpath, temporalPath, 1024);
        ID3DBlob* code;
        if (FAILED(D3DCompileFromFile(wpath, nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE,
                "main", "cs_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &err))) {
            fprintf(stderr, "Temporal compute compile error:\n%s\n", err ? (char*)err->GetBufferPointer() : "?");
            return 1;
        }
        CHECK(dev->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &cs));
    }

    // input texture (RGBA8 UNORM, like an SDR back buffer)
    std::vector<unsigned char> px((size_t)W * H * 4);
    if (!timing || timedInput) {
        std::vector<float> in((size_t)W * H * 4);
        FILE* f = fopen(timing ? timedInput : argv[2], "rb");
        if (!f || fread(in.data(), sizeof(float), in.size(), f) != in.size()) {
            fprintf(stderr, "missing or truncated input image\n");
            return 1;
        }
        fclose(f);
        for (size_t i = 0; i < in.size(); ++i) px[i] = (unsigned char)lrintf(fminf(fmaxf(in[i], 0.f), 1.f) * 255.f);
    } else {
        unsigned s = 12345; for (auto& v : px) { s = s * 1664525u + 1013904223u; v = (unsigned char)(s >> 24); }
    }
    D3D11_TEXTURE2D_DESC td = {}; td.Width = W; td.Height = H; td.MipLevels = 1; td.ArraySize = 1;
    td.Format = srgb ? DXGI_FORMAT_R8G8B8A8_UNORM_SRGB : DXGI_FORMAT_R8G8B8A8_UNORM;
    td.SampleDesc.Count = 1; td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    D3D11_SUBRESOURCE_DATA sd = { px.data(), (UINT)W * 4, 0 };
    std::vector<float> fin;
    if (!timing && getenv("GPURUN_FLOAT_INPUT")) {  // HDR (scRGB) back buffers are float: upload unclamped
        fin.resize((size_t)W * H * 4);
        FILE* f = fopen(argv[2], "rb"); fread(fin.data(), 4, fin.size(), f); fclose(f);
        td.Format = DXGI_FORMAT_R32G32B32A32_FLOAT; sd.pSysMem = fin.data(); sd.SysMemPitch = (UINT)W * 16;
    }
    ID3D11Texture2D* tin; CHECK(dev->CreateTexture2D(&td, &sd, &tin));
    ID3D11ShaderResourceView* srv; CHECK(dev->CreateShaderResourceView(tin, nullptr, &srv));
    const bool floatInput = td.Format == DXGI_FORMAT_R32G32B32A32_FLOAT;

    ID3D11ShaderResourceView* historySources[2] = {};
    ID3D11UnorderedAccessView* historyStorage[3] = {};
    if (temporal) {
        auto historyDesc = td;
        historyDesc.Format = DXGI_FORMAT_R32_UINT;
        historyDesc.BindFlags = D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_UNORDERED_ACCESS;
        const UINT zero[4] = {};
        for (int slot = 0; slot < 3; ++slot) {
            if (slot == 2) {
                historyDesc.Width = (W + 7) / 8;
                historyDesc.Height = (H + 7) / 8;
            }
            ID3D11Texture2D* texture;
            CHECK(dev->CreateTexture2D(&historyDesc, nullptr, &texture));
            CHECK(dev->CreateUnorderedAccessView(texture, nullptr, &historyStorage[slot]));
            ctx->ClearUnorderedAccessViewUint(historyStorage[slot], zero);
            if (slot < 2) CHECK(dev->CreateShaderResourceView(texture, nullptr, &historySources[slot]));
            texture->Release();
        }
    }
    const UINT blocksW = (W + 7) / 8, blocksH = (H + 7) / 8, cellsW = (blocksW + 7) / 8, cellsH = (blocksH + 7) / 8;
    ID3D11RenderTargetView *blockRtv = nullptr, *cellRtv = nullptr, *scaleRtv = nullptr;
    ID3D11ShaderResourceView *blockSrv = nullptr, *cellSrv = nullptr, *scaleSrv = nullptr;
    if (statsPath) {
        D3D11_TEXTURE2D_DESC sdsc = {}; sdsc.MipLevels = 1; sdsc.ArraySize = 1; sdsc.SampleDesc.Count = 1;
        sdsc.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
        ID3D11Texture2D* texture;
        sdsc.Width = blocksW; sdsc.Height = blocksH; sdsc.Format = DXGI_FORMAT_R32G32B32A32_FLOAT;
        CHECK(dev->CreateTexture2D(&sdsc, nullptr, &texture));
        CHECK(dev->CreateRenderTargetView(texture, nullptr, &blockRtv));
        CHECK(dev->CreateShaderResourceView(texture, nullptr, &blockSrv));
        texture->Release();
        sdsc.Width = cellsW; sdsc.Height = cellsH; sdsc.Format = DXGI_FORMAT_R32G32_FLOAT;
        CHECK(dev->CreateTexture2D(&sdsc, nullptr, &texture));
        CHECK(dev->CreateRenderTargetView(texture, nullptr, &cellRtv));
        CHECK(dev->CreateShaderResourceView(texture, nullptr, &cellSrv));
        texture->Release();
        CHECK(dev->CreateTexture2D(&sdsc, nullptr, &texture));
        CHECK(dev->CreateRenderTargetView(texture, nullptr, &scaleRtv));
        CHECK(dev->CreateShaderResourceView(texture, nullptr, &scaleSrv));
        texture->Release();
    }
    // GPURUN_HISTORY_SLOT overrides the history t-slot (P18: the pre-pass and filtered-backbuffer samplers precede it).
    const UINT historySlot = getenv("GPURUN_HISTORY_SLOT") ? (UINT)atoi(getenv("GPURUN_HISTORY_SLOT")) : (statsPath ? statsPasses + 1 : 1);
    // GPURUN_LINEAR_INPUT_SLOT: also bind the input at this pixel-shader t-slot on the compute path (P18 chroma term).
    const int linearInputSlot = getenv("GPURUN_LINEAR_INPUT_SLOT") ? atoi(getenv("GPURUN_LINEAR_INPUT_SLOT")) : -1;
    // optional second texture (float RGBA, same size), bound to t1..t3 (history / intermediate targets)
    ID3D11ShaderResourceView* srv1 = nullptr;
    std::vector<float> f1;
    if (const char* p1 = getenv("GPURUN_TEX1")) {
        f1.assign((size_t)W * H * 4, 0.0f);
        if (strcmp(p1, "zero") != 0) {  // "zero": blank texture (timing runs)
            FILE* f = fopen(p1, "rb"); if (!f) { fprintf(stderr, "no tex1\n"); return 1; }
            fread(f1.data(), 4, f1.size(), f); fclose(f);
        }
        D3D11_TEXTURE2D_DESC t1 = td; t1.Format = DXGI_FORMAT_R32G32B32A32_FLOAT; t1.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        D3D11_SUBRESOURCE_DATA s1 = { f1.data(), (UINT)W * 16, 0 };
        ID3D11Texture2D* tex1; CHECK(dev->CreateTexture2D(&t1, &s1, &tex1));
        CHECK(dev->CreateShaderResourceView(tex1, nullptr, &srv1));
    }

    // Optional full-resolution RGBA16F pre-passes (P17c research shader): HLSL file with entries full0_main,
    // full1_main, ..., drawn after the statistics passes. GPURUN_FULLRES_SLOTS lists per pass (':'-separated) the
    // t-slots its output is bound to for the later passes and the main PS, e.g. "5:6,7".
    // GPURUN_FULLRES_CS: the passes are compute shaders (cs_5_0, 16x16 groups) writing their texture through u0,
    // reading the input at t0 (P17h ACUITY_TANGENT_CS packed pre-pass).
    std::vector<ID3D11PixelShader*> fullPs;
    std::vector<ID3D11ComputeShader*> fullCs;
    std::vector<ID3D11UnorderedAccessView*> fullUav;
    std::vector<ID3D11RenderTargetView*> fullRtv;
    std::vector<ID3D11ShaderResourceView*> fullSrv;
    std::vector<std::vector<int>> fullSlots;
    const bool fullCompute = getenv("GPURUN_FULLRES_CS") != nullptr;
    if (const char* fullPath = getenv("GPURUN_FULLRES")) {
        const char* spec = getenv("GPURUN_FULLRES_SLOTS");
        if (!spec || compute || (temporal && fullCompute)) { fprintf(stderr, "incompatible full-resolution pass options\n"); return 2; }
        fullSlots.emplace_back();
        for (const char* p = spec; *p;) {
            if (*p == ':') { fullSlots.emplace_back(); ++p; continue; }
            if (*p == ',') { ++p; continue; }
            char* end; long slot = strtol(p, &end, 10);
            if (end == p || slot < 1 || slot > 15) { fprintf(stderr, "bad GPURUN_FULLRES_SLOTS\n"); return 2; }
            fullSlots.back().push_back((int)slot); p = end;
        }
        mbstowcs(wpath, fullPath, 1024);
        D3D11_TEXTURE2D_DESC fd = td;
        fd.Format = getenv("GPURUN_FULLRES_FLOAT32") ? DXGI_FORMAT_R32G32B32A32_FLOAT : DXGI_FORMAT_R16G16B16A16_FLOAT;
        fd.BindFlags = fullCompute ? (D3D11_BIND_UNORDERED_ACCESS | D3D11_BIND_SHADER_RESOURCE) : (D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE);
        for (size_t i = 0; i < fullSlots.size(); ++i) {
            char entry[32]; snprintf(entry, sizeof entry, "full%zu_main", i);
            ID3DBlob* code;
            if (FAILED(D3DCompileFromFile(wpath, nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE,
                    entry, fullCompute ? "cs_5_0" : "ps_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &code, &err))) {
                fprintf(stderr, "Full-resolution pass compile error:\n%s\n", err ? (char*)err->GetBufferPointer() : "?");
                return 1;
            }
            ID3D11Texture2D* texture; ID3D11ShaderResourceView* source;
            CHECK(dev->CreateTexture2D(&fd, nullptr, &texture));
            CHECK(dev->CreateShaderResourceView(texture, nullptr, &source));
            if (fullCompute) {
                ID3D11ComputeShader* shader; ID3D11UnorderedAccessView* uav;
                CHECK(dev->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &shader));
                CHECK(dev->CreateUnorderedAccessView(texture, nullptr, &uav));
                fullCs.push_back(shader); fullUav.push_back(uav); fullPs.push_back(nullptr); fullRtv.push_back(nullptr);
            } else {
                ID3D11PixelShader* shader; ID3D11RenderTargetView* view;
                CHECK(dev->CreatePixelShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &shader));
                CHECK(dev->CreateRenderTargetView(texture, nullptr, &view));
                fullPs.push_back(shader); fullRtv.push_back(view);
            }
            texture->Release();
            fullSrv.push_back(source);
        }
    }

    ID3D11RenderTargetView* prepassRtv = nullptr;
    ID3D11ShaderResourceView* prepassSrv = nullptr;
    ID3D11RenderTargetView* legacyRtv = nullptr;
    ID3D11ShaderResourceView* legacySrv = nullptr;
    if (prepass) {
        auto prepassDesc = td;
        prepassDesc.Format = DXGI_FORMAT_R16G16_FLOAT;
        prepassDesc.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
        ID3D11Texture2D* intermediate;
        CHECK(dev->CreateTexture2D(&prepassDesc, nullptr, &intermediate));
        CHECK(dev->CreateRenderTargetView(intermediate, nullptr, &prepassRtv));
        CHECK(dev->CreateShaderResourceView(intermediate, nullptr, &prepassSrv));
        intermediate->Release();
        if (store) {
            ID3D11Texture2D* history;
            CHECK(dev->CreateTexture2D(&prepassDesc, nullptr, &history));
            CHECK(dev->CreateRenderTargetView(history, nullptr, &legacyRtv));
            CHECK(dev->CreateShaderResourceView(history, nullptr, &legacySrv));
            const FLOAT zero[4] = {};
            ctx->ClearRenderTargetView(legacyRtv, zero);
            history->Release();
        }
    }

    // sRGB conversion uses the same typed render target as ReShade's SRGBWriteEnable.
    td.Format = srgb ? DXGI_FORMAT_R8G8B8A8_UNORM_SRGB :
        timing ? DXGI_FORMAT_R8G8B8A8_UNORM : DXGI_FORMAT_R32G32B32A32_FLOAT;
    if (compute && timing) {
        UINT support = 0;
        CHECK(dev->CheckFormatSupport(td.Format, &support));
        if (!(support & D3D11_FORMAT_SUPPORT_TYPED_UNORDERED_ACCESS_VIEW)) {
            fprintf(stderr, "RGBA8 UAV output unavailable\n");
            return 1;
        }
    }
    td.BindFlags = compute ? D3D11_BIND_UNORDERED_ACCESS : D3D11_BIND_RENDER_TARGET;
    ID3D11Texture2D* trt; CHECK(dev->CreateTexture2D(&td, nullptr, &trt));
    ID3D11RenderTargetView* rtv = nullptr;
    ID3D11UnorderedAccessView* uav = nullptr;
    if (compute) {
        CHECK(dev->CreateUnorderedAccessView(trt, nullptr, &uav));
    } else {
        CHECK(dev->CreateRenderTargetView(trt, nullptr, &rtv));
    }

    D3D11_SAMPLER_DESC smp = {}; smp.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT;
    smp.AddressU = smp.AddressV = smp.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP; smp.MaxLOD = D3D11_FLOAT32_MAX;
    ID3D11SamplerState* ss; CHECK(dev->CreateSamplerState(&smp, &ss));
    // second sampler slot: bilinear clamp (for shaders that use filtered taps)
    smp.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
    ID3D11SamplerState* ssl; CHECK(dev->CreateSamplerState(&smp, &ssl));

    D3D11_BUFFER_DESC bd = {}; bd.ByteWidth = (UINT)((ncb + 3) / 4) * 16; bd.Usage = D3D11_USAGE_DEFAULT; bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    D3D11_SUBRESOURCE_DATA cbd = { cb, 0, 0 };
    NISConfig nisConfig = {};
    if (compute) {
        if (!NVSharpenUpdateConfig(nisConfig, (float)atof(nisSharpness), 0, 0, W, H, W, H, 0, 0)) {
            fprintf(stderr, "NIS configuration failed\n");
            return 1;
        }
        bd.ByteWidth = sizeof(nisConfig);
        cbd.pSysMem = &nisConfig;
    }
    ID3D11Buffer* cbuf; CHECK(dev->CreateBuffer(&bd, &cbd, &cbuf));

    D3D11_RASTERIZER_DESC rd = {}; rd.FillMode = D3D11_FILL_SOLID; rd.CullMode = D3D11_CULL_NONE; rd.DepthClipEnable = TRUE;
    ID3D11RasterizerState* rs; CHECK(dev->CreateRasterizerState(&rd, &rs)); ctx->RSSetState(rs);
    D3D11_VIEWPORT vp = { 0, 0, (float)W, (float)H, 0, 1 };
    ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    if (compute) {
        ctx->CSSetShader(cs, nullptr, 0);
        ctx->CSSetShaderResources(0, 1, &srv);
        ctx->CSSetConstantBuffers(0, 1, &cbuf);
        ctx->CSSetSamplers(0, 1, &ssl);
        ctx->CSSetUnorderedAccessViews(0, 1, &uav, nullptr);
    } else {
        ctx->VSSetShader(vs, nullptr, 0);
        ctx->PSSetShader(ps, nullptr, 0);
        ctx->PSSetShaderResources(0, 1, &srv);
        if (srgb) ctx->PSSetShaderResources(2, 1, &srv); // SweetFX CAS COLOR semantic
        if (srv1) { ID3D11ShaderResourceView* s3[3] = { srv1, srv1, srv1 }; ctx->PSSetShaderResources(1, 3, s3); }
        ID3D11SamplerState* sss[2] = { linearSampler ? ssl : ss, ssl };
        ctx->PSSetSamplers(0, 2, sss);
        ctx->PSSetConstantBuffers(0, 1, &cbuf);
        ctx->VSSetConstantBuffers(0, 1, &cbuf);  // effect vertex shaders (GPURUN_EFFECT_VS) read the same uniforms
        ctx->RSSetViewports(1, &vp);
        ctx->OMSetRenderTargets(1, &rtv, nullptr);
    }

    auto draw = [&]() {
        if (compute) {
            ctx->Dispatch((W + 31) / 32, (H + 31) / 32, 1);
            return;
        }
        if (statsPath) {
            ID3D11ShaderResourceView* none[5] = {};
            ctx->PSSetShaderResources(1, 5, none);
            D3D11_VIEWPORT svp = { 0, 0, (float)blocksW, (float)blocksH, 0, 1 };
            ctx->OMSetRenderTargets(1, &blockRtv, nullptr);
            ctx->RSSetViewports(1, &svp);
            ctx->PSSetShader(blockPs, nullptr, 0);
            ctx->Draw(3, 0);
            svp.Width = (float)cellsW; svp.Height = (float)cellsH;
            ctx->OMSetRenderTargets(1, &cellRtv, nullptr);
            ctx->RSSetViewports(1, &svp);
            ctx->PSSetShaderResources(1, 1, &blockSrv);
            ctx->PSSetShader(cellPs, nullptr, 0);
            ctx->Draw(3, 0);
            ctx->PSSetShaderResources(1, 1, none);
            if (statsPasses == 2) {
                ctx->OMSetRenderTargets(1, &rtv, nullptr);
                ctx->RSSetViewports(1, &vp);
                ctx->PSSetShader(ps, nullptr, 0);
                ctx->PSSetShaderResources(1, 1, &blockSrv);  // ReShade binds every declared texture
                ctx->PSSetShaderResources(2, 1, &cellSrv);
                ctx->CSSetShaderResources(2, 1, &cellSrv);
            } else {
            ctx->OMSetRenderTargets(1, &scaleRtv, nullptr);
            ctx->PSSetShaderResources(2, 1, &cellSrv);
            ctx->PSSetShader(scalePs, nullptr, 0);
            ctx->Draw(3, 0);
            ctx->PSSetShaderResources(2, 1, none);
            ctx->OMSetRenderTargets(1, &rtv, nullptr);
            ctx->RSSetViewports(1, &vp);
            ctx->PSSetShader(ps, nullptr, 0);
            ctx->PSSetShaderResources(3, 1, &scaleSrv);
            ctx->CSSetShaderResources(3, 1, &scaleSrv);
            // Acuity P9 pixel-shader path: the filtered backbuffer sampler is declared after the stats
            // textures (t4). Temporal runs use t4/t5 for history and set them below.
            if (!temporal) ctx->PSSetShaderResources(4, 1, &srv);
            else if (linearInputSlot > 0) ctx->PSSetShaderResources(linearInputSlot, 1, &srv);
            }
            ID3D11SamplerState* csSamplers[2] = { ss, ssl };  // ReShade layout: s0 point, s1 linear
            ctx->CSSetSamplers(0, 2, csSamplers);
        }
        if (!fullPs.empty()) {
            ID3D11ShaderResourceView* none = nullptr;
            ctx->RSSetViewports(1, &vp);
            for (size_t i = 0; i < fullPs.size(); ++i) {
                for (int slot : fullSlots[i]) { ctx->PSSetShaderResources(slot, 1, &none); ctx->CSSetShaderResources(slot, 1, &none); }
                if (fullCompute) {
                    ID3D11UnorderedAccessView* noUav = nullptr;
                    ctx->CSSetShader(fullCs[i], nullptr, 0);
                    ctx->CSSetShaderResources(0, 1, &srv);
                    ctx->CSSetUnorderedAccessViews(0, 1, &fullUav[i], nullptr);
                    ctx->Dispatch((W + 15) / 16, (H + 15) / 16, 1);
                    ctx->CSSetUnorderedAccessViews(0, 1, &noUav, nullptr);
                } else {
                    ctx->OMSetRenderTargets(1, &fullRtv[i], nullptr);
                    ctx->PSSetShader(fullPs[i], nullptr, 0);
                    ctx->Draw(3, 0);
                    ctx->OMSetRenderTargets(1, &rtv, nullptr);
                }
                for (int slot : fullSlots[i]) { ctx->PSSetShaderResources(slot, 1, &fullSrv[i]); ctx->CSSetShaderResources(slot, 1, &fullSrv[i]); }  // P18: the compute pass reads them too
            }
            ctx->PSSetShader(ps, nullptr, 0);
        }
        if (prepass) {
            ID3D11ShaderResourceView* noInput[2] = { nullptr, nullptr };
            ctx->PSSetShaderResources(1, 2, noInput);
            ctx->OMSetRenderTargets(1, &prepassRtv, nullptr);
            if (store) ctx->PSSetShaderResources(2, 1, &legacySrv);
            ctx->PSSetShader(prepass, nullptr, 0);
            ctx->Draw(3, 0);
            ctx->OMSetRenderTargets(1, &rtv, nullptr);
            ID3D11ShaderResourceView* inputs[2] = { prepassSrv, store ? nullptr : prepassSrv };
            ctx->PSSetShaderResources(1, 2, inputs);
            ctx->PSSetShader(ps, nullptr, 0);
        }
        if (temporal) {
            ID3D11ShaderResourceView* noInputs[2] = {};
            ctx->PSSetShaderResources(historySlot, 2, noInputs);
            ctx->CSSetShader(cs, nullptr, 0);
            ctx->CSSetShaderResources(0, 1, &srv);
            ctx->CSSetConstantBuffers(0, 1, &cbuf);
            ctx->CSSetUnorderedAccessViews(0, 3, historyStorage, nullptr);
            ctx->Dispatch((W + csGroup - 1) / csGroup, (H + csGroup - 1) / csGroup, 1);
            ID3D11UnorderedAccessView* noStorage[3] = {};
            ctx->CSSetUnorderedAccessViews(0, 3, noStorage, nullptr);
            ctx->PSSetShaderResources(historySlot, 2, historySources);
        }
        ctx->Draw(3, 0);
        if (store) {
            ctx->OMSetRenderTargets(1, &legacyRtv, nullptr);
            ctx->PSSetShader(store, nullptr, 0);
            ctx->Draw(3, 0);
        }
    };

    if (timing) {
        D3D11_QUERY_DESC qd = { D3D11_QUERY_TIMESTAMP_DISJOINT, 0 };
        ID3D11Query *qdis, *q0, *q1; CHECK(dev->CreateQuery(&qd, &qdis));
        qd.Query = D3D11_QUERY_TIMESTAMP; CHECK(dev->CreateQuery(&qd, &q0)); CHECK(dev->CreateQuery(&qd, &q1));
        std::vector<double> samples;
        auto repeat = [&]() {
            // The candidate frame counter occupies word eight of the ReShade constant block.
            if (temporal) {
                cbv[8].i++;
                ctx->UpdateSubresource(cbuf, 0, nullptr, cbv, 0, 0);
            }
            draw();
        };
        for (int rep = 0; rep < 7; ++rep) {
            for (int i = 0; i < 50; ++i) repeat();
            ctx->Begin(qdis); ctx->End(q0);
            for (int i = 0; i < iters; ++i) repeat();
            ctx->End(q1); ctx->End(qdis);
            D3D11_QUERY_DATA_TIMESTAMP_DISJOINT dj; UINT64 t0, t1;
            while (ctx->GetData(qdis, &dj, sizeof(dj), 0) != S_OK) {}
            while (ctx->GetData(q0, &t0, sizeof(t0), 0) != S_OK) {}
            while (ctx->GetData(q1, &t1, sizeof(t1), 0) != S_OK) {}
            if (!dj.Disjoint) samples.push_back(double(t1 - t0) / dj.Frequency * 1000.0 / iters);
        }
        if (samples.empty()) {
            fprintf(stderr, "all timing samples were disjoint\n");
            return 1;
        }
        std::sort(samples.begin(), samples.end());
        printf("%.6f\n", samples[samples.size() / 2]);
        return 0;
    }
    td.Usage = D3D11_USAGE_STAGING; td.BindFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    ID3D11Texture2D* st; CHECK(dev->CreateTexture2D(&td, nullptr, &st));
    FILE* fo = fopen(argv[5], "wb");
    if (!fo) { fprintf(stderr, "could not write output\n"); return 1; }
    FILE* inputs = nullptr;
    FILE* updates = nullptr;
    std::vector<float> nextFrame;
    if (frameCount > 1) {
        inputs = fopen(argv[2], "rb");
        updates = fopen(updatesPath, "rb");
        if (!inputs || !updates) { fprintf(stderr, "missing sequence or constants\n"); return 1; }
        nextFrame.resize((size_t)W * H * 4);
    }
    std::vector<float> converted((size_t)W * 4);
    for (int frame = 0; frame < frameCount; ++frame) {
        if (inputs) {
            if (fread(nextFrame.data(), sizeof(float), nextFrame.size(), inputs) != nextFrame.size() ||
                fread(cbv, sizeof(cbv[0]), 16, updates) != 16) {
                fprintf(stderr, "truncated sequence or constants at frame %d\n", frame);
                return 1;
            }
            if (floatInput) {
                ctx->UpdateSubresource(tin, 0, nullptr, nextFrame.data(), (UINT)W * 16, 0);
            } else {
                std::transform(nextFrame.begin(), nextFrame.end(), px.begin(),
                    [](float value) { return (unsigned char)lrintf(fminf(fmaxf(value, 0.f), 1.f) * 255.f); });
                ctx->UpdateSubresource(tin, 0, nullptr, px.data(), (UINT)W * 4, 0);
            }
            ctx->UpdateSubresource(cbuf, 0, nullptr, cbv, 0, 0);
        }
        draw();
        ctx->CopyResource(st, trt);
        D3D11_MAPPED_SUBRESOURCE m;
        CHECK(ctx->Map(st, 0, D3D11_MAP_READ, 0, &m));
        for (int y = 0; y < H; ++y) {
            const auto* row = static_cast<const unsigned char*>(m.pData) + (size_t)y * m.RowPitch;
            if (srgb) {
                std::transform(row, row + converted.size(), converted.begin(),
                    [](unsigned char v) { return float(v) / 255.f; });
                fwrite(converted.data(), sizeof(float), converted.size(), fo);
            } else {
                fwrite(row, 16, W, fo);
            }
        }
        ctx->Unmap(st, 0);
    }
    if (inputs) fclose(inputs);
    if (updates) fclose(updates);
    fclose(fo);
    printf("ok\n");
    return 0;
}
