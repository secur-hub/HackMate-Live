// DirectX 9. dx9.exe: un triangolo arancione su fondo blu, colori riletti dalla scheda.
//            dx9.exe velocita: 1000 disegni con texture per fotogramma, tre giri da 4 secondi.
#define COBJMACROS
#include "tempi.h"
#include <d3d9.h>
#define CK(x) do { HRESULT h_ = (x); if (FAILED(h_)) { printf("FAIL %s %08lx\n", #x, h_); return 1; } } while (0)
typedef struct { float x, y, z, w; DWORD c; float u, v; } V;
#define FVF (D3DFVF_XYZRHW | D3DFVF_DIFFUSE | D3DFVF_TEX1)
int main(int argc, char **argv) {
    int vel = argc > 1; setvbuf(stdout, NULL, _IONBF, 0); HWND w = finestra("DirectX 9", 640, 480);
    IDirect3D9 *d9 = Direct3DCreate9(D3D_SDK_VERSION); if (!d9) { puts("FAIL Direct3DCreate9"); return 1; }
    D3DADAPTER_IDENTIFIER9 id; if (SUCCEEDED(IDirect3D9_GetAdapterIdentifier(d9, 0, 0, &id))) printf("adapter: %s\n", id.Description);
    D3DPRESENT_PARAMETERS pp = {.BackBufferWidth = 640, .BackBufferHeight = 480, .BackBufferFormat = D3DFMT_X8R8G8B8, .BackBufferCount = 1, .SwapEffect = D3DSWAPEFFECT_DISCARD, .hDeviceWindow = w, .Windowed = TRUE, .PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE};
    IDirect3DDevice9 *d; CK(IDirect3D9_CreateDevice(d9, 0, D3DDEVTYPE_HAL, w, D3DCREATE_HARDWARE_VERTEXPROCESSING, &pp, &d));
    IDirect3DDevice9_SetRenderState(d, D3DRS_LIGHTING, FALSE); IDirect3DDevice9_SetRenderState(d, D3DRS_CULLMODE, D3DCULL_NONE);
    IDirect3DTexture9 *tx[8];
    for (int i = 0; i < 8; i++) {
        D3DLOCKED_RECT r; CK(IDirect3DDevice9_CreateTexture(d, 128, 128, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_MANAGED, &tx[i], NULL)); CK(IDirect3DTexture9_LockRect(tx[i], 0, &r, NULL, 0));
        for (int y = 0; y < 128; y++) for (int x = 0; x < 128; x++) ((DWORD *)((BYTE *)r.pBits + y * r.Pitch))[x] = 0xff404040 + (((x ^ y) * (i + 1)) & 127) * 0x010101;
        IDirect3DTexture9_UnlockRect(tx[i], 0);
    }
    V t[3] = {{320, 60, 0, 1, 0xffff8000, 0, 0}, {580, 420, 0, 1, 0xffff8000, 1, 0}, {60, 420, 0, 1, 0xffff8000, 0, 1}};
    if (!vel) {
        IDirect3DSurface9 *b, *s; CK(IDirect3DDevice9_CreateOffscreenPlainSurface(d, 640, 480, D3DFMT_X8R8G8B8, D3DPOOL_SYSTEMMEM, &s, NULL));
        CK(IDirect3DDevice9_Clear(d, 0, NULL, D3DCLEAR_TARGET, 0xff0000ff, 1, 0)); CK(IDirect3DDevice9_BeginScene(d)); CK(IDirect3DDevice9_SetFVF(d, FVF));
        CK(IDirect3DDevice9_DrawPrimitiveUP(d, D3DPT_TRIANGLELIST, 1, t, sizeof(V))); CK(IDirect3DDevice9_EndScene(d));
        CK(IDirect3DDevice9_GetBackBuffer(d, 0, 0, D3DBACKBUFFER_TYPE_MONO, &b)); CK(IDirect3DDevice9_GetRenderTargetData(d, b, s)); IDirect3DSurface9_Release(b);
        D3DLOCKED_RECT r; CK(IDirect3DSurface9_LockRect(s, &r, NULL, D3DLOCK_READONLY));
        DWORD mezzo = ((DWORD *)((BYTE *)r.pBits + 300 * r.Pitch))[320] & 0xffffff, angolo = ((DWORD *)((BYTE *)r.pBits + 10 * r.Pitch))[10] & 0xffffff; IDirect3DSurface9_UnlockRect(s);
        CK(IDirect3DDevice9_Present(d, NULL, NULL, NULL, NULL)); messaggi(); Sleep(2000);
        int ok = mezzo == 0xff8000 && angolo == 0x0000ff; printf("%s centre %06lx corner %06lx\n", ok ? "PASS" : "FAIL", mezzo, angolo); return !ok;
    }
    double riscaldo = adesso() + 1500;
    for (int g = 0; g < 3; g++) {
        double t0 = 0, prima = 0, x;
        for (;;) {
            CK(IDirect3DDevice9_Clear(d, 0, NULL, D3DCLEAR_TARGET, 0xff000040, 1, 0)); CK(IDirect3DDevice9_BeginScene(d)); CK(IDirect3DDevice9_SetFVF(d, FVF));
            for (int i = 0; i < 1000; i++) {
                float a = i % 40 * 16, b = i / 40 * 19; V q[3] = {{a, b, 0, 1, 0xffffffff, 0, 0}, {a + 14, b, 0, 1, 0xffffff00, 1, 0}, {a, b + 17, 0, 1, 0xff00ffff, 0, 1}};
                IDirect3DDevice9_SetTexture(d, 0, (IDirect3DBaseTexture9 *)tx[i & 7]); CK(IDirect3DDevice9_DrawPrimitiveUP(d, D3DPT_TRIANGLELIST, 1, q, sizeof(V)));
            }
            CK(IDirect3DDevice9_EndScene(d)); CK(IDirect3DDevice9_Present(d, NULL, NULL, NULL, NULL)); messaggi(); x = adesso();
            if (x < riscaldo) continue;
            if (!t0) t0 = x; else if (nt < MAXF) tempi[nt++] = x - prima;
            prima = x; if (x - t0 > 4000) break;
        }
        chiudi_giro("disegni");
    }
    riassunto("dx9"); return 0;
}
