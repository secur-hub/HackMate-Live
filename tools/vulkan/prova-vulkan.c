/* HackMate-Live: un programma Windows che usa Vulkan e controlla da solo che cosa vede. LGPL-2.1 o successiva.
 *   prova-vulkan.exe [ESITO.txt [-tieni SECONDI] [-solo-scheda] [-scheda N]]      (con il doppio clic l'esito va accanto al programma)
 * Un cubo con sei facce di colore diverso e una cornice nera: i colori si rileggono dalla memoria della scheda a ogni passo.
 * Scrive una riga per prova, «ok» o «NO», poi FINE. Nessun dato personale: solo scheda, misure e tempi. */
#define VK_USE_PLATFORM_WIN32_KHR
#define VK_NO_PROTOTYPES
#include <windows.h>
#include <stdio.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <vulkan/vulkan.h>
#include "cubo.vert.h"
#include "cubo.frag.h"

static FILE *esito; static int bene, male; static const char *volatile passo = "avvio"; static volatile LONG battito;
static void riga(const char *f, ...) { va_list a; va_start(a, f); char b[900]; vsnprintf(b, sizeof b, f, a); va_end(a); puts(b); fflush(stdout); if (esito) { fputs(b, esito); fputs("\n", esito); fflush(esito); } }
static int prova(int va, const char *f, ...) { va_list a; va_start(a, f); char b[800]; vsnprintf(b, sizeof b, f, a); va_end(a); if (va) bene++; else male++; riga("%s  %s", va ? "ok" : "NO", b); return va; }
static void fine(int u) { riga("FINE ok=%d no=%d", bene, male); if (esito) fclose(esito); TerminateProcess(GetCurrentProcess(), u); }
static DWORD WINAPI guardia(void *x) { (void)x; LONG v = -1; for (int n = 0;; n++) { Sleep(1000); if (battito != v) { v = battito; n = 0; } if (n > 60) { prova(0, "%s: fermo da 60 secondi", passo); fine(3); } } return 0; }
static LONG WINAPI caduta(EXCEPTION_POINTERS *e) { prova(0, "%s: il programma cade, codice %08lx", passo, (unsigned long)e->ExceptionRecord->ExceptionCode); fine(4); return 0; }
static void inizia(const char *n) { passo = n; battito++; }

#define GLOBALI(X) X(vkEnumerateInstanceExtensionProperties) X(vkCreateInstance)
#define ISTANZA(X) X(vkDestroyInstance) X(vkEnumeratePhysicalDevices) X(vkGetPhysicalDeviceProperties) X(vkGetPhysicalDeviceFeatures) X(vkGetPhysicalDeviceMemoryProperties) \
    X(vkGetPhysicalDeviceQueueFamilyProperties) X(vkGetPhysicalDeviceFormatProperties) X(vkEnumerateDeviceExtensionProperties) X(vkCreateDevice) X(vkGetDeviceProcAddr) X(vkDestroySurfaceKHR) \
    X(vkCreateWin32SurfaceKHR) X(vkGetPhysicalDeviceSurfaceSupportKHR) X(vkGetPhysicalDeviceSurfaceCapabilitiesKHR) X(vkGetPhysicalDeviceSurfaceFormatsKHR) X(vkGetPhysicalDeviceSurfacePresentModesKHR)
#define SCHEDA(X) X(vkDestroyDevice) X(vkGetDeviceQueue) X(vkDeviceWaitIdle) X(vkCreateBuffer) X(vkDestroyBuffer) X(vkGetBufferMemoryRequirements) X(vkAllocateMemory) X(vkFreeMemory) X(vkBindBufferMemory) \
    X(vkMapMemory) X(vkUnmapMemory) X(vkCreateImage) X(vkDestroyImage) X(vkGetImageMemoryRequirements) X(vkBindImageMemory) X(vkCreateImageView) X(vkDestroyImageView) X(vkCreateSampler) \
    X(vkCreateCommandPool) X(vkAllocateCommandBuffers) X(vkBeginCommandBuffer) X(vkEndCommandBuffer) X(vkQueueSubmit) X(vkQueueWaitIdle) X(vkCreateFence) X(vkWaitForFences) X(vkResetFences) \
    X(vkCreateSemaphore) X(vkDestroySemaphore) X(vkCreateSwapchainKHR) X(vkDestroySwapchainKHR) X(vkGetSwapchainImagesKHR) X(vkAcquireNextImageKHR) X(vkQueuePresentKHR) X(vkCreateRenderPass) \
    X(vkCreateFramebuffer) X(vkDestroyFramebuffer) X(vkCreateShaderModule) X(vkCreateDescriptorSetLayout) X(vkCreateDescriptorPool) X(vkAllocateDescriptorSets) X(vkUpdateDescriptorSets) \
    X(vkCreatePipelineLayout) X(vkCreateGraphicsPipelines) X(vkCmdPipelineBarrier) X(vkCmdCopyBuffer) X(vkCmdCopyBufferToImage) X(vkCmdCopyImageToBuffer) X(vkCmdBeginRenderPass) \
    X(vkCmdEndRenderPass) X(vkCmdBindPipeline) X(vkCmdBindDescriptorSets) X(vkCmdBindVertexBuffers) X(vkCmdBindIndexBuffer) X(vkCmdSetViewport) X(vkCmdSetScissor) X(vkCmdPushConstants) X(vkCmdDrawIndexed)
#define D(n) static PFN_##n n;
GLOBALI(D) ISTANZA(D) SCHEDA(D)
static PFN_vkGetInstanceProcAddr vkGetInstanceProcAddr; static PFN_vkGetPhysicalDeviceProperties2 vkGetPhysicalDeviceProperties2;

static VkInstance ist; static VkPhysicalDevice pd; static VkDevice dev; static VkQueue coda; static uint32_t fam; static VkPhysicalDeviceMemoryProperties mem;
static VkCommandPool cp; static VkCommandBuffer cb[2]; static VkFence rec[2]; static VkSemaphore preso[2]; static int giro;
static VkRenderPass rp; static VkPipeline pl; static VkPipelineLayout pll; static VkDescriptorSet ds; static VkFormat profondo; static VkFormat fmt = VK_FORMAT_UNDEFINED;
static VkBuffer vb, ib, letto; static VkDeviceMemory letto_m; static VkDeviceSize letto_n; static VkResult ultimo;

static void controlla(VkResult r, const char *che) { ultimo = r; if (r < 0) { prova(0, "%s: %s risponde %d", passo, che, r); fine(2); } }
#define V(x) controlla(x, #x)

static uint32_t tipo(uint32_t bit, VkMemoryPropertyFlags f) { for (uint32_t i = 0; i < mem.memoryTypeCount; i++) if (bit >> i & 1 && (mem.memoryTypes[i].propertyFlags & f) == f) return i; return ~0u; }
static VkBuffer buffer(VkDeviceSize n, VkBufferUsageFlags u, VkMemoryPropertyFlags f, VkDeviceMemory *m)
{
    VkBuffer b; VkMemoryRequirements q;
    V(vkCreateBuffer(dev, &(VkBufferCreateInfo){VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = n, .usage = u}, NULL, &b));
    vkGetBufferMemoryRequirements(dev, b, &q); uint32_t t = tipo(q.memoryTypeBits, f); if (t == ~0u) t = tipo(q.memoryTypeBits, 0);
    V(vkAllocateMemory(dev, &(VkMemoryAllocateInfo){VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = q.size, .memoryTypeIndex = t}, NULL, m));
    V(vkBindBufferMemory(dev, b, *m, 0)); return b;
}
static VkImage immagine(uint32_t w, uint32_t h, VkFormat f, VkImageUsageFlags u, VkImageAspectFlags a, VkDeviceMemory *m, VkImageView *v)
{
    VkImage i; VkMemoryRequirements q;
    V(vkCreateImage(dev, &(VkImageCreateInfo){VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = f, .extent = {w, h, 1}, .mipLevels = 1, .arrayLayers = 1,
        .samples = 1, .tiling = VK_IMAGE_TILING_OPTIMAL, .usage = u}, NULL, &i));
    vkGetImageMemoryRequirements(dev, i, &q);
    V(vkAllocateMemory(dev, &(VkMemoryAllocateInfo){VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = q.size, .memoryTypeIndex = tipo(q.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT)}, NULL, m));
    V(vkBindImageMemory(dev, i, *m, 0));
    V(vkCreateImageView(dev, &(VkImageViewCreateInfo){VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = i, .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = f, .subresourceRange = {a, 0, 1, 0, 1}}, NULL, v));
    return i;
}
static VkCommandBuffer apri(void)
{
    VkCommandBuffer c; V(vkAllocateCommandBuffers(dev, &(VkCommandBufferAllocateInfo){VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = cp, .commandBufferCount = 1}, &c));
    V(vkBeginCommandBuffer(c, &(VkCommandBufferBeginInfo){VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT})); return c;
}
static void chiudi(VkCommandBuffer c) { V(vkEndCommandBuffer(c)); V(vkQueueSubmit(coda, 1, &(VkSubmitInfo){VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &c}, 0)); V(vkQueueWaitIdle(coda)); }
static void passa(VkCommandBuffer c, VkImage i, VkImageLayout da, VkImageLayout a, VkAccessFlags x, VkAccessFlags y, VkPipelineStageFlags s, VkPipelineStageFlags t)
{
    vkCmdPipelineBarrier(c, s, t, 0, 0, NULL, 0, NULL, 1, &(VkImageMemoryBarrier){VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, .srcAccessMask = x, .dstAccessMask = y, .oldLayout = da, .newLayout = a,
        .srcQueueFamilyIndex = ~0u, .dstQueueFamilyIndex = ~0u, .image = i, .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}});
}
#define VEDE (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)
/* mette dei dati nella memoria della scheda passando da un appoggio */
static VkBuffer riempi(const void *d, VkDeviceSize n, VkBufferUsageFlags u)
{
    VkDeviceMemory m, m2; void *p; VkBuffer a = buffer(n, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, VEDE, &m), b = buffer(n, u | VK_BUFFER_USAGE_TRANSFER_DST_BIT, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, &m2);
    V(vkMapMemory(dev, m, 0, n, 0, &p)); memcpy(p, d, n); vkUnmapMemory(dev, m);
    VkCommandBuffer c = apri(); vkCmdCopyBuffer(c, a, b, 1, &(VkBufferCopy){0, 0, n}); chiudi(c); vkDestroyBuffer(dev, a, NULL); vkFreeMemory(dev, m, NULL); return b;
}

/* facce: normale, colore; il colore si legge al centro */
static const float N[6][3] = {{0,0,-1},{0,0,1},{-1,0,0},{1,0,0},{0,-1,0},{0,1,0}};
static const int C[6][3] = {{255,0,255},{0,255,0},{255,0,0},{0,0,255},{255,255,0},{0,255,255}};
static const char *CN[6] = {"magenta","verde","rosso","blu","giallo","celeste"};
static const int FONDO[3] = {26, 51, 102};

typedef struct { HWND h; VkSurfaceKHR s; VkSwapchainKHR sc; uint32_t n, w, a; VkImage im[16]; VkImageView iv[16]; VkFramebuffer fb[16]; VkSemaphore pronto[16]; VkImage zi; VkDeviceMemory zm; VkImageView zv; VkPresentModeKHR modo; int legge; } Fin;

static LRESULT CALLBACK finestra(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if (m == WM_ERASEBKGND) return 1;
    if (m == WM_CLOSE) return 0;
    return DefWindowProcW(h, m, w, l);
}
static void messaggi(int ms) { MSG m; DWORD t = GetTickCount(); do { while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&m); DispatchMessageW(&m); } if (ms) Sleep(5); } while ((int)(GetTickCount() - t) < ms); }

static void smonta(Fin *f)
{
    if (!f->sc) return;
    V(vkDeviceWaitIdle(dev));
    for (uint32_t i = 0; i < f->n; i++) { vkDestroyFramebuffer(dev, f->fb[i], NULL); vkDestroyImageView(dev, f->iv[i], NULL); vkDestroySemaphore(dev, f->pronto[i], NULL); }
    vkDestroyImageView(dev, f->zv, NULL); vkDestroyImage(dev, f->zi, NULL); vkFreeMemory(dev, f->zm, NULL);
}
static int catena(Fin *f, VkPresentModeKHR modo)
{
    VkSurfaceCapabilitiesKHR k; V(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(pd, f->s, &k));
    if (k.currentExtent.width == ~0u) { RECT r; GetClientRect(f->h, &r); k.currentExtent.width = r.right; k.currentExtent.height = r.bottom; }
    if (!k.currentExtent.width || !k.currentExtent.height) return 0;
    uint32_t n = k.minImageCount + 1; if (k.maxImageCount && n > k.maxImageCount) n = k.maxImageCount;
    f->legge = !!(k.supportedUsageFlags & VK_IMAGE_USAGE_TRANSFER_SRC_BIT); smonta(f); VkSwapchainKHR vecchia = f->sc;
    V(vkCreateSwapchainKHR(dev, &(VkSwapchainCreateInfoKHR){VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR, .surface = f->s, .minImageCount = n, .imageFormat = fmt, .imageColorSpace = VK_COLOR_SPACE_SRGB_NONLINEAR_KHR,
        .imageExtent = k.currentExtent, .imageArrayLayers = 1, .imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | (f->legge ? VK_IMAGE_USAGE_TRANSFER_SRC_BIT : 0), .preTransform = k.currentTransform,
        .compositeAlpha = k.supportedCompositeAlpha & VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR ? VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR : VK_COMPOSITE_ALPHA_INHERIT_BIT_KHR, .presentMode = modo, .clipped = VK_TRUE, .oldSwapchain = vecchia}, NULL, &f->sc));
    if (vecchia) vkDestroySwapchainKHR(dev, vecchia, NULL);
    f->w = k.currentExtent.width; f->a = k.currentExtent.height; f->modo = modo; f->n = 16; V(vkGetSwapchainImagesKHR(dev, f->sc, &f->n, f->im));
    f->zi = immagine(f->w, f->a, profondo, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT, VK_IMAGE_ASPECT_DEPTH_BIT, &f->zm, &f->zv);
    for (uint32_t i = 0; i < f->n; i++) {
        V(vkCreateImageView(dev, &(VkImageViewCreateInfo){VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = f->im[i], .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = fmt, .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}}, NULL, &f->iv[i]));
        V(vkCreateFramebuffer(dev, &(VkFramebufferCreateInfo){VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, .renderPass = rp, .attachmentCount = 2, .pAttachments = (VkImageView[]){f->iv[i], f->zv}, .width = f->w, .height = f->a, .layers = 1}, NULL, &f->fb[i]));
        V(vkCreateSemaphore(dev, &(VkSemaphoreCreateInfo){VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO}, NULL, &f->pronto[i]));
    }
    return 1;
}
static void apri_finestra(Fin *f, HWND padre, int x, int y, int w, int a, const wchar_t *t)
{
    memset(f, 0, sizeof *f); DWORD s = padre ? WS_CHILD | WS_VISIBLE : WS_OVERLAPPEDWINDOW | WS_VISIBLE; RECT r = {0, 0, w, a}; if (!padre) AdjustWindowRect(&r, s, FALSE);
    f->h = CreateWindowW(L"ProvaVulkan", t, s, x, y, r.right - r.left, r.bottom - r.top, padre, NULL, GetModuleHandleW(NULL), NULL); if (!padre) SetForegroundWindow(f->h); messaggi(300);
    V(vkCreateWin32SurfaceKHR(ist, &(VkWin32SurfaceCreateInfoKHR){VK_STRUCTURE_TYPE_WIN32_SURFACE_CREATE_INFO_KHR, .hinstance = GetModuleHandleW(NULL), .hwnd = f->h}, NULL, &f->s));
}
static void via(Fin *f) { smonta(f); if (f->sc) vkDestroySwapchainKHR(dev, f->sc, NULL); vkDestroySurfaceKHR(ist, f->s, NULL); DestroyWindow(f->h); messaggi(50); memset(f, 0, sizeof *f); }

/* matrice per colonne: gira attorno a X e poi a Y, sposta, prospettiva. *davanti = la faccia più vicina */
static void matrice(const Fin *f, float ax, float ay, float sx, float sy, float k, float m[16], int *davanti)
{
    float cx = cosf(ax), nx = sinf(ax), cy = cosf(ay), ny = sinf(ay), d = f->w < f->a ? f->w : f->a, px = 1.5f * d / f->w, py = 1.5f * d / f->a, zn = 0.5f, zf = 20;
    float R[3][3] = {{cy, ny * nx, ny * cx}, {0, cx, -nx}, {-ny, cy * nx, cy * cx}};   /* righe */
    if (davanti) { float b = 9; for (int i = 0; i < 6; i++) { float z = R[2][0] * N[i][0] + R[2][1] * N[i][1] + R[2][2] * N[i][2]; if (z < b) { b = z; *davanti = i; } } }
    for (int c = 0; c < 3; c++) { m[c * 4] = px * k * R[0][c]; m[c * 4 + 1] = py * k * R[1][c]; m[c * 4 + 2] = zf / (zf - zn) * k * R[2][c]; m[c * 4 + 3] = k * R[2][c]; }
    m[12] = px * sx; m[13] = py * sy; m[14] = zf / (zf - zn) * (3 - zn); m[15] = 3;
}
/* un fotogramma; quanti > 1: tanti cubi piccoli. leggi: copia l'immagine finita in «letto» */
static VkResult disegna(Fin *f, float ax, float ay, int quanti, int leggi, int *davanti)
{
    uint32_t i; int g = giro++ & 1; float m[16]; battito++;
    V(vkWaitForFences(dev, 1, &rec[g], VK_TRUE, ~0ull)); VkResult r = vkAcquireNextImageKHR(dev, f->sc, 5000000000ull, preso[g], 0, &i);
    if (r == VK_ERROR_OUT_OF_DATE_KHR) return r;
    if (r == VK_TIMEOUT || r == VK_NOT_READY) { prova(0, "%s: nessuna immagine libera in 5 secondi", passo); fine(2); }
    V(r); V(vkResetFences(dev, 1, &rec[g])); VkCommandBuffer c = cb[g];
    V(vkBeginCommandBuffer(c, &(VkCommandBufferBeginInfo){VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT}));
    VkClearValue cl[2] = {{.color = {{FONDO[0] / 255.f, FONDO[1] / 255.f, FONDO[2] / 255.f, 1}}}, {.depthStencil = {1, 0}}};
    vkCmdBeginRenderPass(c, &(VkRenderPassBeginInfo){VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = rp, .framebuffer = f->fb[i], .renderArea = {{0, 0}, {f->w, f->a}}, .clearValueCount = 2, .pClearValues = cl}, VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, pl); vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, pll, 0, 1, &ds, 0, NULL);
    vkCmdBindVertexBuffers(c, 0, 1, &vb, &(VkDeviceSize){0}); vkCmdBindIndexBuffer(c, ib, 0, VK_INDEX_TYPE_UINT16);
    vkCmdSetViewport(c, 0, 1, &(VkViewport){0, 0, f->w, f->a, 0, 1}); vkCmdSetScissor(c, 0, 1, &(VkRect2D){{0, 0}, {f->w, f->a}});
    for (int q = 0; q < quanti; q++) {
        if (quanti == 1) matrice(f, ax, ay, 0, 0, 1, m, davanti); else matrice(f, ax + q, ay + q * 0.3f, (q % 50 - 24.5f) / 14, (q / 50 % 50 - 24.5f) / 14, 0.02f, m, NULL);
        vkCmdPushConstants(c, pll, VK_SHADER_STAGE_VERTEX_BIT, 0, 64, m); vkCmdDrawIndexed(c, 36, 1, 0, 0, 0);
    }
    vkCmdEndRenderPass(c);
    if (leggi && f->legge) {
        VkDeviceSize n = (VkDeviceSize)f->w * f->a * 4;
        if (n > letto_n) { if (letto) { V(vkDeviceWaitIdle(dev)); vkDestroyBuffer(dev, letto, NULL); vkFreeMemory(dev, letto_m, NULL); } letto = buffer(n, VK_BUFFER_USAGE_TRANSFER_DST_BIT, VEDE, &letto_m); letto_n = n; }
        passa(c, f->im[i], VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT);
        vkCmdCopyImageToBuffer(c, f->im[i], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, letto, 1, &(VkBufferImageCopy){.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .imageExtent = {f->w, f->a, 1}});
        passa(c, f->im[i], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR, VK_ACCESS_TRANSFER_READ_BIT, 0, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT);
        vkCmdPipelineBarrier(c, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &(VkMemoryBarrier){VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT}, 0, NULL, 0, NULL);
    }
    V(vkEndCommandBuffer(c));
    V(vkQueueSubmit(coda, 1, &(VkSubmitInfo){VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = 1, .pWaitSemaphores = &preso[g], .pWaitDstStageMask = &(VkPipelineStageFlags){VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT},
        .commandBufferCount = 1, .pCommandBuffers = &c, .signalSemaphoreCount = 1, .pSignalSemaphores = &f->pronto[i]}, rec[g]));
    r = vkQueuePresentKHR(coda, &(VkPresentInfoKHR){VK_STRUCTURE_TYPE_PRESENT_INFO_KHR, .waitSemaphoreCount = 1, .pWaitSemaphores = &f->pronto[i], .swapchainCount = 1, .pSwapchains = &f->sc, .pImageIndices = &i});
    if (r != VK_ERROR_OUT_OF_DATE_KHR) V(r);
    if (leggi) V(vkWaitForFences(dev, 1, &rec[g], VK_TRUE, ~0ull));
    messaggi(0); return r;
}
static int punto(const uint8_t *p, const Fin *f, float x, float y, const int c[3])   /* x, y da -1 a 1, nella misura del lato corto */
{
    float d = f->w < f->a ? f->w : f->a; int px = (int)(f->w / 2.f + x * d / 2), py = (int)(f->a / 2.f + y * d / 2); p += ((size_t)py * f->w + px) * 4;
    int bgr = fmt == VK_FORMAT_B8G8R8A8_UNORM || fmt == VK_FORMAT_B8G8R8A8_SRGB;
    return abs(p[bgr ? 2 : 0] - c[0]) <= 6 && abs(p[1] - c[1]) <= 6 && abs(p[bgr ? 0 : 2] - c[2]) <= 6;
}
/* le sei facce, ferme: colore al centro e ai quattro lati, cornice nera, sfondo. Torna le facce giuste */
static int facce(Fin *f, char *dove, size_t n)
{
    static const float A[6][2] = {{0, 0}, {0, 3.14159265f}, {0, 1.57079633f}, {0, -1.57079633f}, {1.57079633f, 0}, {-1.57079633f, 0}}; int giuste = 0, viste = 0; *dove = 0;
    if (!f->legge) { snprintf(dove, n, "la scheda non lascia rileggere la finestra"); return 6; }
    for (int i = 0; i < 6; i++) {
        int d = 0, s = 0; void *v; if (disegna(f, A[i][0], A[i][1], 1, 1, &d) == VK_ERROR_OUT_OF_DATE_KHR) { snprintf(dove, n, "finestra cambiata durante la prova"); return giuste; }
        V(vkMapMemory(dev, letto_m, 0, VK_WHOLE_SIZE, 0, &v)); static const int nero[3];
        s += !punto(v, f, 0, 0, C[d]);
        for (int j = 0; j < 4; j++) { float x = (float[]){1, -1, 0, 0}[j], y = (float[]){0, 0, 1, -1}[j]; s += !punto(v, f, x * .4f, y * .4f, C[d]); s += !punto(v, f, x * .66f, y * .66f, nero); s += !punto(v, f, x * .9f, y * .9f, FONDO); }
        if (s) { uint8_t *p = (uint8_t *)v + ((size_t)(f->a / 2) * f->w + f->w / 2) * 4; snprintf(dove + strlen(dove), n - strlen(dove), " %s: %d punti sbagliati su 13 (al centro %d,%d,%d)", CN[d], s, p[0], p[1], p[2]); } else { giuste++; viste |= 1 << d; }
        vkUnmapMemory(dev, letto_m);
    }
    if (giuste == 6 && viste != 63) { snprintf(dove, n, "facce viste %x", viste); return 0; }
    return giuste;
}
static void prova_misura(Fin *f, const char *nome, int w, int a)
{
    char d[500]; inizia(nome); int k = catena(f, f->modo); RECT r; GetClientRect(f->h, &r);
    if (!k) { prova(0, "%s: finestra vuota", nome); return; }
    for (int i = 0; i < 5; i++) if (disegna(f, i * .1f, i * .1f, 1, 0, NULL) == VK_ERROR_OUT_OF_DATE_KHR) { catena(f, f->modo); }
    int g = facce(f, d, sizeof d);
    prova(g == 6 && (int)f->w == r.right && (int)f->a == r.bottom && (!w || (abs(r.right - w) <= 2 && abs(r.bottom - a) <= 2)), "%s: finestra %ldx%ld, disegno %ux%u, facce giuste %d su 6%s", nome, r.right, r.bottom, f->w, f->a, g, d);
}
static double ora(void) { LARGE_INTEGER t, f; QueryPerformanceCounter(&t); QueryPerformanceFrequency(&f); return (double)t.QuadPart / f.QuadPart; }

int main(int argc, char **argv)
{
    int tieni = 0, solo = 0, scelta = -1; if (argc > 1 && argv[1][0] != '-') esito = fopen(argv[1], "w");
    if (argc == 1) { /* doppio clic: l'esito accanto al programma, e il cubo resta fermo un poco */
        wchar_t q[MAX_PATH]; DWORD k = GetModuleFileNameW(NULL, q, MAX_PATH); if (k > 4 && k < MAX_PATH) { wcscpy(q + k - 3, L"txt"); esito = _wfopen(q, L"w"); } tieni = 8; }
    for (int i = 1; i < argc; i++) { if (!strcmp(argv[i], "-tieni") && i + 1 < argc) tieni = atoi(argv[i + 1]); if (!strcmp(argv[i], "-solo-scheda")) solo = 1; if (!strcmp(argv[i], "-scheda") && i + 1 < argc) scelta = atoi(argv[i + 1]); }
    if (argc == 2 && !strcmp(argv[1], "-finestra")) { /* niente Vulkan: solo una finestra che si apre e si chiude, per avvii.sh */
        HWND h = CreateWindowW(L"STATIC", L"Prova", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 100, 100, 300, 200, NULL, NULL, NULL, NULL); UpdateWindow(h); DestroyWindow(h); return !h; }
    SetProcessDPIAware(); SetErrorMode(SEM_NOGPFAULTERRORBOX | SEM_FAILCRITICALERRORS); SetUnhandledExceptionFilter(caduta); CreateThread(NULL, 0, guardia, NULL, 0, NULL);
    const char *(CDECL *wv)(void) = (void *)GetProcAddress(GetModuleHandleW(L"ntdll"), "wine_get_version");
    riga("Prova Vulkan di HackMate, %d bit, %s%s", (int)sizeof(void *) * 8, wv ? "Wine " : "Windows", wv ? wv() : "");

    inizia("caricatore"); HMODULE lib = LoadLibraryW(L"vulkan-1.dll"); if (!prova(!!lib, "vulkan-1.dll si carica")) fine(1);
    vkGetInstanceProcAddr = (void *)GetProcAddress(lib, "vkGetInstanceProcAddr");
#define G(n) n = (void *)vkGetInstanceProcAddr(NULL, #n);
    GLOBALI(G)
    static VkExtensionProperties ex[512]; uint32_t n = 512, sup = 0, w32 = 0; vkEnumerateInstanceExtensionProperties(NULL, &n, ex);
    for (uint32_t i = 0; i < n; i++) { sup |= !strcmp(ex[i].extensionName, "VK_KHR_surface"); w32 |= !strcmp(ex[i].extensionName, "VK_KHR_win32_surface"); }
    prova(sup && w32, "estensioni dell'istanza: %u, finestre %s", n, sup && w32 ? "si" : "NO");
    inizia("istanza"); const char *ie[] = {"VK_KHR_surface", "VK_KHR_win32_surface"};
    VkResult r = vkCreateInstance(&(VkInstanceCreateInfo){VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &(VkApplicationInfo){VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "prova-vulkan", .apiVersion = VK_API_VERSION_1_1},
        .enabledExtensionCount = sup && w32 ? 2 : 0, .ppEnabledExtensionNames = ie}, NULL, &ist);
    if (!prova(r == VK_SUCCESS, "istanza: risposta %d", r)) fine(1);
#define I(n) n = (void *)vkGetInstanceProcAddr(ist, #n);
    ISTANZA(I) vkGetPhysicalDeviceProperties2 = (void *)vkGetInstanceProcAddr(ist, "vkGetPhysicalDeviceProperties2");

    inizia("schede"); VkPhysicalDevice pds[8]; n = 8; r = vkEnumeratePhysicalDevices(ist, &n, pds); if (!prova(r >= 0 && n, "schede: %u, risposta %d", n, r)) fine(1);
    int meglio = -1; static VkPhysicalDeviceProperties pp;
    for (uint32_t i = 0; i < n; i++) {
        VkPhysicalDeviceProperties p; VkPhysicalDeviceFeatures u; vkGetPhysicalDeviceProperties(pds[i], &p); vkGetPhysicalDeviceFeatures(pds[i], &u); vkGetPhysicalDeviceMemoryProperties(pds[i], &mem);
        VkPhysicalDeviceDriverProperties dp = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES}; if (vkGetPhysicalDeviceProperties2 && p.apiVersion >= VK_API_VERSION_1_1) vkGetPhysicalDeviceProperties2(pds[i], &(VkPhysicalDeviceProperties2){VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext = &dp});
        uint32_t ne = 0; vkEnumerateDeviceExtensionProperties(pds[i], NULL, &ne, NULL); unsigned long long mb = 0; for (uint32_t h = 0; h < mem.memoryHeapCount; h++) if (mem.memoryHeaps[h].flags & VK_MEMORY_HEAP_DEVICE_LOCAL_BIT) mb += mem.memoryHeaps[h].size >> 20;
        riga("    scheda %u: %s (%04x:%04x, tipo %d), Vulkan %u.%u.%u, driver %s %s, %u estensioni, memoria %llu MB", i, p.deviceName, p.vendorID, p.deviceID, p.deviceType, VK_API_VERSION_MAJOR(p.apiVersion), VK_API_VERSION_MINOR(p.apiVersion), VK_API_VERSION_PATCH(p.apiVersion), dp.driverName, dp.driverInfo, ne, mb);
        riga("    puo': geometria %d, tassellazione %d, texture BC %d, anisotropia %d, 64 bit %d, linee %d, logicOp %d, doppio disegno %d, scritture dai vertici %d; immagini fino a %u", u.geometryShader, u.tessellationShader, u.textureCompressionBC, u.samplerAnisotropy, u.shaderInt64, u.fillModeNonSolid, u.logicOp, u.dualSrcBlend, u.vertexPipelineStoresAndAtomics, p.limits.maxImageDimension2D);
        int v = p.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU ? 3 : p.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU ? 2 : 1; if ((int)i == scelta) v = 9; if (v > meglio) { meglio = v; pd = pds[i]; pp = p; }
    }
    vkGetPhysicalDeviceMemoryProperties(pd, &mem);

    inizia("dispositivo"); VkQueueFamilyProperties q[16]; n = 16; vkGetPhysicalDeviceQueueFamilyProperties(pd, &n, q); for (fam = 0; fam < n && !(q[fam].queueFlags & VK_QUEUE_GRAPHICS_BIT); fam++); const char *de[] = {"VK_KHR_swapchain"};
    r = vkCreateDevice(pd, &(VkDeviceCreateInfo){VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1, .pQueueCreateInfos = &(VkDeviceQueueCreateInfo){VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = fam, .queueCount = 1, .pQueuePriorities = &(float){1}},
        .enabledExtensionCount = 1, .ppEnabledExtensionNames = de}, NULL, &dev);
    if (!prova(r == VK_SUCCESS, "dispositivo su %s: risposta %d", pp.deviceName, r)) fine(1);
#define S(n) n = (void *)vkGetDeviceProcAddr(dev, #n); if (!n) { prova(0, "manca la funzione %s", #n); fine(1); }
    SCHEDA(S)
    vkGetDeviceQueue(dev, fam, 0, &coda); V(vkCreateCommandPool(dev, &(VkCommandPoolCreateInfo){VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, .queueFamilyIndex = fam}, NULL, &cp));
    V(vkAllocateCommandBuffers(dev, &(VkCommandBufferAllocateInfo){VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = cp, .commandBufferCount = 2}, cb));
    for (int i = 0; i < 2; i++) { V(vkCreateFence(dev, &(VkFenceCreateInfo){VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, .flags = VK_FENCE_CREATE_SIGNALED_BIT}, NULL, &rec[i])); V(vkCreateSemaphore(dev, &(VkSemaphoreCreateInfo){VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO}, NULL, &preso[i])); }

    inizia("memoria"); int sb = 0; void *p = NULL;
    for (int k = 0; k < 8; k++) {   /* misure diverse, anche non multiple di una pagina */
        uint32_t c = (uint32_t[]){1, 64, 1000, 4096, 16385, 262144, 1048577, 8388608}[k]; uint32_t *d = malloc(c * 4); for (uint32_t i = 0; i < c; i++) d[i] = i * 2654435761u + k;
        VkBuffer a = riempi(d, c * 4, VK_BUFFER_USAGE_TRANSFER_SRC_BIT); VkDeviceMemory m; VkBuffer b = buffer(c * 4, VK_BUFFER_USAGE_TRANSFER_DST_BIT, VEDE, &m); VkCommandBuffer x = apri(); vkCmdCopyBuffer(x, a, b, 1, &(VkBufferCopy){0, 0, c * 4}); chiudi(x);
        V(vkMapMemory(dev, m, 0, VK_WHOLE_SIZE, 0, &p)); if (memcmp(p, d, c * 4)) sb++; vkUnmapMemory(dev, m); vkDestroyBuffer(dev, a, NULL); vkDestroyBuffer(dev, b, NULL); vkFreeMemory(dev, m, NULL); free(d);
    }
    prova(!sb, "memoria: andata e ritorno dalla scheda, 8 misure fino a 32 MB, sbagliate %d (puntatore %p)", sb, p);
    if (solo) { vkDestroyDevice(dev, NULL); vkDestroyInstance(ist, NULL); prova(1, "chiusura"); fine(male != 0); }

    inizia("finestra"); RegisterClassW(&(WNDCLASSW){.lpfnWndProc = finestra, .hInstance = GetModuleHandleW(NULL), .lpszClassName = L"ProvaVulkan", .hCursor = LoadCursorW(NULL, (void *)IDC_ARROW)}); static Fin F, H;
    apri_finestra(&F, NULL, 60, 60, 640, 480, L"Prova Vulkan HackMate"); VkBool32 si = 0; V(vkGetPhysicalDeviceSurfaceSupportKHR(pd, fam, F.s, &si)); prova(si, "la scheda sa disegnare in una finestra");
    static VkSurfaceFormatKHR sf[128]; n = 128; V(vkGetPhysicalDeviceSurfaceFormatsKHR(pd, F.s, &n, sf)); for (uint32_t i = 0; i < n && !fmt; i++) if (sf[i].format == VK_FORMAT_B8G8R8A8_UNORM || sf[i].format == VK_FORMAT_R8G8B8A8_UNORM) fmt = sf[i].format; if (!prova(fmt != 0, "formati della finestra: %u, scelto %d", n, fmt)) fine(1);
    VkPresentModeKHR pm[8]; n = 8; V(vkGetPhysicalDeviceSurfacePresentModesKHR(pd, F.s, &n, pm)); VkPresentModeKHR svelto = VK_PRESENT_MODE_FIFO_KHR; char ms[64] = ""; for (uint32_t i = 0; i < n; i++) { sprintf(ms + strlen(ms), " %d", pm[i]); if (pm[i] == VK_PRESENT_MODE_IMMEDIATE_KHR) svelto = pm[i]; } riga("    modi di presentazione:%s", ms);
    for (int i = 0; i < 3 && !profondo; i++) { VkFormat z = (VkFormat[]){VK_FORMAT_D32_SFLOAT, VK_FORMAT_X8_D24_UNORM_PACK32, VK_FORMAT_D16_UNORM}[i]; VkFormatProperties fp; vkGetPhysicalDeviceFormatProperties(pd, z, &fp); if (fp.optimalTilingFeatures & VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT) profondo = z; }

    inizia("disegno"); float v[24][8]; uint16_t ix[36]; for (int i = 0; i < 6; i++) { int a = N[i][0] ? 0 : N[i][1] ? 1 : 2, b = (a + 1) % 3, c = (a + 2) % 3; for (int j = 0; j < 4; j++) { float x = j & 1 ? 1 : -1, y = j & 2 ? 1 : -1, *o = v[i * 4 + j]; o[a] = N[i][a]; o[b] = x; o[c] = y; o[3] = x / 2 + .5f; o[4] = y / 2 + .5f; for (int k = 0; k < 3; k++) o[5 + k] = C[i][k] / 255.f; } for (int j = 0; j < 6; j++) ix[i * 6 + j] = i * 4 + (int[]){0, 1, 2, 2, 1, 3}[j]; }
    vb = riempi(v, sizeof v, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT); ib = riempi(ix, sizeof ix, VK_BUFFER_USAGE_INDEX_BUFFER_BIT);
    static uint32_t tx[64 * 64]; for (int y = 0; y < 64; y++) for (int x = 0; x < 64; x++) tx[y * 64 + x] = x < 8 || y < 8 || x > 55 || y > 55 ? 0xff000000 : 0xffffffff;
    VkDeviceMemory tm; VkImageView tv; VkImage ti = immagine(64, 64, VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT, VK_IMAGE_ASPECT_COLOR_BIT, &tm, &tv); VkBuffer tb = riempi(tx, sizeof tx, VK_BUFFER_USAGE_TRANSFER_SRC_BIT); VkCommandBuffer x = apri();
    passa(x, ti, 0, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0, VK_ACCESS_TRANSFER_WRITE_BIT, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT); vkCmdCopyBufferToImage(x, tb, ti, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &(VkBufferImageCopy){.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .imageExtent = {64, 64, 1}});
    passa(x, ti, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT); chiudi(x);
    VkSampler sa; V(vkCreateSampler(dev, &(VkSamplerCreateInfo){VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, .magFilter = VK_FILTER_LINEAR, .minFilter = VK_FILTER_LINEAR, .addressModeU = 2, .addressModeV = 2, .addressModeW = 2}, NULL, &sa));
    VkDescriptorSetLayout dl; V(vkCreateDescriptorSetLayout(dev, &(VkDescriptorSetLayoutCreateInfo){VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, .bindingCount = 1, .pBindings = &(VkDescriptorSetLayoutBinding){0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT}}, NULL, &dl));
    VkDescriptorPool dpo; V(vkCreateDescriptorPool(dev, &(VkDescriptorPoolCreateInfo){VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = 1, .poolSizeCount = 1, .pPoolSizes = &(VkDescriptorPoolSize){VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1}}, NULL, &dpo));
    V(vkAllocateDescriptorSets(dev, &(VkDescriptorSetAllocateInfo){VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = dpo, .descriptorSetCount = 1, .pSetLayouts = &dl}, &ds));
    vkUpdateDescriptorSets(dev, 1, &(VkWriteDescriptorSet){VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = ds, .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = &(VkDescriptorImageInfo){sa, tv, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL}}, 0, NULL);
    V(vkCreatePipelineLayout(dev, &(VkPipelineLayoutCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1, .pSetLayouts = &dl, .pushConstantRangeCount = 1, .pPushConstantRanges = &(VkPushConstantRange){VK_SHADER_STAGE_VERTEX_BIT, 0, 64}}, NULL, &pll));
    V(vkCreateRenderPass(dev, &(VkRenderPassCreateInfo){VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, .attachmentCount = 2, .pAttachments = (VkAttachmentDescription[]){
        {0, fmt, 1, VK_ATTACHMENT_LOAD_OP_CLEAR, VK_ATTACHMENT_STORE_OP_STORE, 2, 1, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR}, {0, profondo, 1, VK_ATTACHMENT_LOAD_OP_CLEAR, VK_ATTACHMENT_STORE_OP_DONT_CARE, 2, 1, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL}},
        .subpassCount = 1, .pSubpasses = &(VkSubpassDescription){.colorAttachmentCount = 1, .pColorAttachments = &(VkAttachmentReference){0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL}, .pDepthStencilAttachment = &(VkAttachmentReference){1, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL}},
        .dependencyCount = 1, .pDependencies = &(VkSubpassDependency){VK_SUBPASS_EXTERNAL, 0, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT, VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT, VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT}}, NULL, &rp));
    VkShaderModule sv, sg; V(vkCreateShaderModule(dev, &(VkShaderModuleCreateInfo){VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = sizeof cubo_vert, .pCode = cubo_vert}, NULL, &sv)); V(vkCreateShaderModule(dev, &(VkShaderModuleCreateInfo){VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = sizeof cubo_frag, .pCode = cubo_frag}, NULL, &sg)); double t0 = ora();
    V(vkCreateGraphicsPipelines(dev, 0, 1, &(VkGraphicsPipelineCreateInfo){VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .stageCount = 2, .pStages = (VkPipelineShaderStageCreateInfo[]){{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = sv, .pName = "main"}, {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = sg, .pName = "main"}},
        .pVertexInputState = &(VkPipelineVertexInputStateCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO, .vertexBindingDescriptionCount = 1, .pVertexBindingDescriptions = &(VkVertexInputBindingDescription){0, 32, VK_VERTEX_INPUT_RATE_VERTEX}, .vertexAttributeDescriptionCount = 3, .pVertexAttributeDescriptions = (VkVertexInputAttributeDescription[]){{0, 0, VK_FORMAT_R32G32B32_SFLOAT, 0}, {1, 0, VK_FORMAT_R32G32_SFLOAT, 12}, {2, 0, VK_FORMAT_R32G32B32_SFLOAT, 20}}},
        .pInputAssemblyState = &(VkPipelineInputAssemblyStateCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST}, .pViewportState = &(VkPipelineViewportStateCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .scissorCount = 1},
        .pRasterizationState = &(VkPipelineRasterizationStateCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .lineWidth = 1}, .pMultisampleState = &(VkPipelineMultisampleStateCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = 1},
        .pDepthStencilState = &(VkPipelineDepthStencilStateCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO, .depthTestEnable = 1, .depthWriteEnable = 1, .depthCompareOp = VK_COMPARE_OP_LESS}, .pColorBlendState = &(VkPipelineColorBlendStateCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1, .pAttachments = &(VkPipelineColorBlendAttachmentState){.colorWriteMask = 15}},
        .pDynamicState = &(VkPipelineDynamicStateCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO, .dynamicStateCount = 2, .pDynamicStates = (VkDynamicState[]){VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR}}, .layout = pll, .renderPass = rp}, NULL, &pl));
    riga("    preparazione degli shader: %.0f ms", (ora() - t0) * 1000);

    F.modo = VK_PRESENT_MODE_FIFO_KHR; prova_misura(&F, "cubo", 640, 480);
    if (tieni) { inizia("cubo fermo"); riga("    cubo fermo, faccia magenta"); for (double t = ora(); ora() - t < tieni;) { if (disegna(&F, 0, 0, 1, 0, NULL)) catena(&F, F.modo); messaggi(30); } }
    inizia("cubo che gira"); int fg = 0, rifatte = 0; double t = ora(), lento = 0, prima = t; while (ora() - t < 4) { float a = (float)(ora() - t); if (disegna(&F, a, a * 1.3f, 1, 0, NULL)) { catena(&F, F.modo); rifatte++; } double o = ora(); if (o - prima > lento) lento = o - prima; prima = o; fg++; }
    prova(fg > 20 && !rifatte, "cubo che gira: %.0f fotogrammi al secondo, il piu' lento %.0f ms, finestra rifatta %d volte", fg / 4.0, lento * 1000, rifatte);

    static const int M[5][2] = {{800, 600}, {333, 555}, {1000, 500}, {200, 150}, {640, 480}};
    for (int i = 0; i < 5; i++) { char nm[64]; sprintf(nm, "misura %dx%d", M[i][0], M[i][1]); inizia(nm); RECT c = {0, 0, M[i][0], M[i][1]}; AdjustWindowRect(&c, WS_OVERLAPPEDWINDOW, FALSE); SetWindowPos(F.h, NULL, 0, 0, c.right - c.left, c.bottom - c.top, SWP_NOMOVE | SWP_NOZORDER); messaggi(300); prova_misura(&F, _strdup(nm), M[i][0], M[i][1]); }
    inizia("schermo intero"); WINDOWPLACEMENT wp = {sizeof wp}; GetWindowPlacement(F.h, &wp); MONITORINFO mi = {sizeof mi}; GetMonitorInfoW(MonitorFromWindow(F.h, MONITOR_DEFAULTTONEAREST), &mi); int mw = mi.rcMonitor.right - mi.rcMonitor.left, ma = mi.rcMonitor.bottom - mi.rcMonitor.top;
    SetWindowLongW(F.h, GWL_STYLE, WS_POPUP | WS_VISIBLE); SetWindowPos(F.h, HWND_TOP, mi.rcMonitor.left, mi.rcMonitor.top, mw, ma, SWP_FRAMECHANGED); messaggi(1500); prova_misura(&F, "schermo intero", mw, ma);
    if (tieni) { inizia("schermo intero fermo"); riga("    schermo intero fermo"); for (t = ora(); ora() - t < tieni;) { if (disegna(&F, 0, 0, 1, 0, NULL)) catena(&F, F.modo); messaggi(30); } }
    SetWindowLongW(F.h, GWL_STYLE, WS_OVERLAPPEDWINDOW | WS_VISIBLE); SetWindowPlacement(F.h, &wp); SetWindowPos(F.h, NULL, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED); messaggi(1500); prova_misura(&F, "di nuovo in finestra", 640, 480);

    inizia("finestra dentro un'altra"); apri_finestra(&H, F.h, 40, 30, 300, 200, L"figlia"); H.modo = VK_PRESENT_MODE_FIFO_KHR; prova_misura(&H, "finestra dentro un'altra", 300, 200); via(&H);
    inizia("due finestre"); apri_finestra(&H, NULL, 760, 60, 320, 240, L"Prova Vulkan, seconda"); H.modo = VK_PRESENT_MODE_FIFO_KHR; prova_misura(&H, "seconda finestra", 320, 240); prova_misura(&F, "prima finestra, con la seconda aperta", 640, 480); via(&H);

    inizia("velocita"); static const int Q[2] = {1, 2500};
    for (int k = 0; k < 2; k++) { catena(&F, svelto); fg = 0; t = ora(); while (ora() - t < 4) { float a = (float)(ora() - t); if (disegna(&F, a, a * 1.3f, Q[k], 0, NULL)) catena(&F, svelto); fg++; } riga("VELOCITA %d disegni a fotogramma: %.0f fps (modo %d)", Q[k], fg / (ora() - t), svelto); }

    inizia("chiusura"); via(&F); V(vkDeviceWaitIdle(dev)); vkDestroyDevice(dev, NULL); vkDestroyInstance(ist, NULL); prova(1, "chiusura"); fine(male != 0); return 0;
}
