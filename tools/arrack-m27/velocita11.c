// DirectX 11, velocità in una finestra 1280x720. velocita11.exe MODO [seme]
//   disegni    3000 disegni per fotogramma, ognuno con i suoi dati e la sua texture: pesa sul processore
//   triangoli  un milione di triangoli in un disegno solo: pesa sulla geometria
//   pixel      schermo pieno, molte letture di texture e molti conti per punto: pesa sulla scheda video
//   shader     40 shader mai visti (il seme li rende nuovi): quanto si aspetta la prima volta e la seconda
#define COBJMACROS
#include "tempi.h"
#include <d3d11.h>
#include <d3dcompiler.h>
#include <string.h>
#define CK(x) do { HRESULT h_ = (x); if (FAILED(h_)) { printf("FAIL %s %08lx\n", #x, h_); return 1; } } while (0)
#define L 1280
#define A 720
static const char src[] =
"cbuffer c:register(b0){float4 pos; float4 col;} Texture2D t:register(t0); SamplerState s:register(s0);"
"struct O{float4 p:SV_Position; float2 u:U; float4 c:C;};"
"O vd(uint i:SV_VertexID){O o; uint q=i%6; float2 k=float2((q==1||q==2||q==4)?1:0,(q==2||q==4||q==5)?1:0); o.p=float4(pos.xy+k*pos.zw,0.5,1); o.u=k; o.c=col; return o;}"
"O vt(uint i:SV_VertexID){O o; uint q=i%6; uint n=i/6; float2 k=float2((q==1||q==2||q==4)?1:0,(q==2||q==4||q==5)?1:0); float2 g=float2(n%1000,n/1000)+k; o.p=float4(g.x/500-1,1-g.y/250+0.01*sin(g.x*0.1+pos.x),0.5,1); o.u=g*0.05; o.c=float4(1,1,1,1); return o;}"
"O vp(uint i:SV_VertexID){O o; float2 k=float2(i==1?2:0,i==2?2:0); o.p=float4(k.x*2-1,1-k.y*2,0.5,1); o.u=k; o.c=float4(1,1,1,1); return o;}"
"float4 pd(O o):SV_Target{return t.Sample(s,o.u)*o.c;}"
"float4 pp(O o):SV_Target{float4 r=0; float2 u=o.u; [loop] for(int i=0;i<48;i++){r+=t.SampleLevel(s,u,0); u=frac(u*1.07+0.013*sin(r.xy+pos.x));} return r/48+0.1;}"
"\n#ifdef K\nfloat4 ps(O o):SV_Target{float3 c=frac(o.p.xyz*(K)*0.001); [unroll] for(int i=0;i<12;i++) c=frac(c*1.37+sin(c.yzx*(i+(K)*0.01+1))); return float4(c+0.2,1);}\n#endif\n";
static ID3DBlob *compila(const char *f, const char *t, const char *k) {
    D3D_SHADER_MACRO m[2] = {{"K", k}, {0}}; ID3DBlob *b = NULL, *e = NULL;
    if (FAILED(D3DCompile(src, sizeof src - 1, NULL, k ? m : NULL, NULL, f, t, 0, 0, &b, &e))) printf("FAIL %s: %s\n", f, e ? (char *)ID3D10Blob_GetBufferPointer(e) : "?");
    return b;
}
int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0); const char *modo = argc > 1 ? argv[1] : "disegni"; int seme = argc > 2 ? atoi(argv[2]) : 1, shader = !strcmp(modo, "shader");
    int tri = !strcmp(modo, "triangoli"), pix = !strcmp(modo, "pixel"); HWND w = finestra("DirectX 11", L, A);
    DXGI_SWAP_CHAIN_DESC sd = {{L, A, {0, 1}, DXGI_FORMAT_R8G8B8A8_UNORM}, {1, 0}, DXGI_USAGE_RENDER_TARGET_OUTPUT, 2, w, TRUE, DXGI_SWAP_EFFECT_DISCARD, 0};
    IDXGISwapChain *sc; ID3D11Device *d; ID3D11DeviceContext *c; ID3D11Texture2D *bb, *st; ID3D11RenderTargetView *rv;
    CK(D3D11CreateDeviceAndSwapChain(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, NULL, 0, D3D11_SDK_VERSION, &sd, &sc, &d, NULL, &c));
    CK(IDXGISwapChain_GetBuffer(sc, 0, &IID_ID3D11Texture2D, (void **)&bb)); CK(ID3D11Device_CreateRenderTargetView(d, (ID3D11Resource *)bb, NULL, &rv));
    D3D11_TEXTURE2D_DESC td; ID3D11Texture2D_GetDesc(bb, &td); td.BindFlags = 0; td.MiscFlags = 0; td.Usage = D3D11_USAGE_STAGING; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ; CK(ID3D11Device_CreateTexture2D(d, &td, NULL, &st));
    D3D11_BUFFER_DESC bd = {32, D3D11_USAGE_DYNAMIC, D3D11_BIND_CONSTANT_BUFFER, D3D11_CPU_ACCESS_WRITE}; ID3D11Buffer *cb; CK(ID3D11Device_CreateBuffer(d, &bd, NULL, &cb));
    static DWORD px[256 * 256]; ID3D11ShaderResourceView *sv[16];
    for (int i = 0; i < 16; i++) {
        for (int y = 0; y < 256; y++) for (int x = 0; x < 256; x++) px[y * 256 + x] = 0xff404040 + (((x ^ y) * (i + 1)) & 127) * 0x010101;
        D3D11_TEXTURE2D_DESC q = {256, 256, 1, 1, DXGI_FORMAT_R8G8B8A8_UNORM, {1, 0}, D3D11_USAGE_IMMUTABLE, D3D11_BIND_SHADER_RESOURCE}; D3D11_SUBRESOURCE_DATA sr = {px, 1024, 0}; ID3D11Texture2D *x;
        CK(ID3D11Device_CreateTexture2D(d, &q, &sr, &x)); CK(ID3D11Device_CreateShaderResourceView(d, (ID3D11Resource *)x, NULL, &sv[i])); ID3D11Texture2D_Release(x);
    }
    D3D11_SAMPLER_DESC ss = {.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR, .AddressU = D3D11_TEXTURE_ADDRESS_WRAP, .AddressV = D3D11_TEXTURE_ADDRESS_WRAP, .AddressW = D3D11_TEXTURE_ADDRESS_WRAP, .MaxLOD = 100}; ID3D11SamplerState *sm; CK(ID3D11Device_CreateSamplerState(d, &ss, &sm));
    D3D11_RASTERIZER_DESC rd = {.FillMode = D3D11_FILL_SOLID, .CullMode = D3D11_CULL_NONE, .DepthClipEnable = TRUE}; ID3D11RasterizerState *rs; CK(ID3D11Device_CreateRasterizerState(d, &rd, &rs));
    ID3DBlob *vb = compila(tri ? "vt" : pix || shader ? "vp" : "vd", "vs_5_0", NULL), *pb = compila(pix ? "pp" : "pd", "ps_5_0", NULL); if (!vb || !pb) return 1;
    ID3D11VertexShader *vs; ID3D11PixelShader *ps; CK(ID3D11Device_CreateVertexShader(d, ID3D10Blob_GetBufferPointer(vb), ID3D10Blob_GetBufferSize(vb), NULL, &vs)); CK(ID3D11Device_CreatePixelShader(d, ID3D10Blob_GetBufferPointer(pb), ID3D10Blob_GetBufferSize(pb), NULL, &ps));
    ID3D11DeviceContext_IASetPrimitiveTopology(c, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST); ID3D11DeviceContext_VSSetShader(c, vs, NULL, 0); ID3D11DeviceContext_PSSetShader(c, ps, NULL, 0); ID3D11DeviceContext_RSSetState(c, rs);
    ID3D11DeviceContext_VSSetConstantBuffers(c, 0, 1, &cb); ID3D11DeviceContext_PSSetConstantBuffers(c, 0, 1, &cb); ID3D11DeviceContext_PSSetSamplers(c, 0, 1, &sm); ID3D11DeviceContext_PSSetShaderResources(c, 0, 1, &sv[0]);
    D3D11_VIEWPORT vp = {0, 0, L, A, 0, 1}, piccola = {0, 0, L / 8, A / 8, 0, 1}; D3D11_MAPPED_SUBRESOURCE m; const float nero[4] = {0, 0, 0, 1}; int acceso = 0;
#define RILEGGI() do { ID3D11DeviceContext_CopyResource(c, (ID3D11Resource *)st, (ID3D11Resource *)bb); CK(ID3D11DeviceContext_Map(c, (ID3D11Resource *)st, 0, D3D11_MAP_READ, 0, &m)); acceso = 0; \
        for (int y = 8; y < A; y += 16) for (int x = 8; x < L; x += 16) acceso += (((DWORD *)((BYTE *)m.pData + y * m.RowPitch))[x] & 0xffffff) != 0; ID3D11DeviceContext_Unmap(c, (ID3D11Resource *)st, 0); } while (0)
    if (shader) {
        static ID3DBlob *b[40]; char k[16]; double t0 = adesso(); for (int i = 0; i < 40; i++) { sprintf(k, "%d", (seme % 9000 + 1) * 40 + i); if (!(b[i] = compila("ps", "ps_5_0", k))) return 1; }
        double t1 = adesso(); ID3D11DeviceContext_OMSetRenderTargets(c, 1, &rv, NULL); ID3D11DeviceContext_RSSetViewports(c, 1, &vp); ID3D11DeviceContext_ClearRenderTargetView(c, rv, nero);
        for (int i = 0; i < 40; i++) { ID3D11PixelShader *q; CK(ID3D11Device_CreatePixelShader(d, ID3D10Blob_GetBufferPointer(b[i]), ID3D10Blob_GetBufferSize(b[i]), NULL, &q)); ID3D11DeviceContext_PSSetShader(c, q, NULL, 0); ID3D11DeviceContext_Draw(c, 3, 0); }
        RILEGGI(); double t2 = adesso(); printf("lettura HLSL %.0f ms\nVELOCITA shader: 40 in %.0f ms\n", t1 - t0, t2 - t1); printf("%s punti accesi %d\n", acceso ? "PASS" : "FAIL", acceso); return !acceso;
    }
    double grande = 0; int f = 0, letto = 0;
    for (int g = 0; g < 4; g++) {   // tre giri a schermo intero, poi uno con un'area 64 volte più piccola: se non accelera, il limite non è la scheda video
        double t0 = 0, prima = 0, x, riscaldo = adesso() + (g ? 500 : 2000);
        for (;; f++) {
            ID3D11DeviceContext_OMSetRenderTargets(c, 1, &rv, NULL); ID3D11DeviceContext_RSSetViewports(c, 1, g == 3 ? &piccola : &vp); ID3D11DeviceContext_ClearRenderTargetView(c, rv, nero);
            for (int i = 0, n = tri || pix ? 1 : 3000; i < n; i++) {
                float v[8] = {i % 75 / 37.5f - 1, i / 75 / 20.f - 1, .024f, .045f, (i & 3) / 3.f, .5f, 1, 1}; if (tri || pix) v[0] = f * .05f;
                CK(ID3D11DeviceContext_Map(c, (ID3D11Resource *)cb, 0, D3D11_MAP_WRITE_DISCARD, 0, &m)); memcpy(m.pData, v, 32); ID3D11DeviceContext_Unmap(c, (ID3D11Resource *)cb, 0);
                if (!tri && !pix) ID3D11DeviceContext_PSSetShaderResources(c, 0, 1, &sv[i & 15]);
                ID3D11DeviceContext_Draw(c, tri ? 3000000 : pix ? 3 : 6, 0);
            }
            x = adesso(); if (g == 2 && t0 && x - t0 > 4000) { RILEGGI(); letto = 1; }
            CK(IDXGISwapChain_Present(sc, 0, 0)); messaggi(); x = adesso();
            if (x < riscaldo) continue;
            if (!t0) t0 = x; else if (nt < MAXF) tempi[nt++] = x - prima;
            prima = x; if (x - t0 > (g == 3 ? 2000 : 4000) && (g != 2 || letto)) break;
        }
        if (g == 2) nt -= nt > 3;   // l'ultimo fotogramma rilegge l'immagine: non conta
        chiudi_giro(g == 3 ? "area piccola" : modo); if (g == 2) { char n[32]; sprintf(n, "dx11 %s", modo); grande = mediane[1]; riassunto(n); }
    }
    double r = grande / mediane[0]; printf("LIMITE %s: %s (area piccola %.1f volte più veloce)\n", modo, r > 1.5 ? "scheda video" : tri ? "geometria o processore" : "processore", r);
    printf("%s punti accesi %d\n", acceso ? "PASS" : "FAIL", acceso); return !acceso;
}
