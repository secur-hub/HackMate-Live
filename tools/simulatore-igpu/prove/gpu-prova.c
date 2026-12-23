/* Prova del motore 3D vuoto di hml-igd (sistema Linux di prova, i915): la GPU scrive tre numeri in memoria attraverso
 * la PPGTT, sul motore 3D (STORE_DATA_IMM, PIPE_CONTROL) e su quello di copia (MI_FLUSH_DW). Atteso: «PROVA GPU OK».
 *   gcc -O2 -static -o gpu-prova gpu-prova.c */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <drm/i915_drm.h>

static int fd;
static uint32_t bo(uint64_t size) { struct drm_i915_gem_create c = { .size = size }; ioctl(fd, DRM_IOCTL_I915_GEM_CREATE, &c); return c.handle; }
static void *map(uint32_t h, uint64_t size) { struct drm_i915_gem_mmap m = { .handle = h, .size = size }; if (ioctl(fd, DRM_IOCTL_I915_GEM_MMAP, &m)) return NULL; return (void *)(uintptr_t)m.addr_ptr; }

static int run(unsigned ring, uint32_t tgt, uint32_t *cmds, int n, const char *nome, int *rel, uint32_t *delta, int nrel)
{
    struct drm_i915_gem_relocation_entry re[4] = { 0 };
    for (int k = 0; k < nrel; k++) {
        re[k].target_handle = tgt; re[k].offset = rel[k] * 4; re[k].delta = delta[k];
        re[k].presumed_offset = ~0ull; re[k].read_domains = I915_GEM_DOMAIN_RENDER; re[k].write_domain = I915_GEM_DOMAIN_RENDER;
    }
    uint32_t b = bo(4096);
    uint32_t *p = map(b, 4096);
    memcpy(p, cmds, n * 4);
    struct drm_i915_gem_exec_object2 o[2] = {
        { .handle = tgt, .flags = EXEC_OBJECT_WRITE },
        { .handle = b, .relocation_count = nrel, .relocs_ptr = (uintptr_t)re },
    };
    struct drm_i915_gem_execbuffer2 e = { .buffers_ptr = (uintptr_t)o, .buffer_count = 2, .batch_len = 4096,
                                          .flags = ring };
    int r = ioctl(fd, DRM_IOCTL_I915_GEM_EXECBUFFER2, &e);
    printf("execbuffer %s: %d %s\n", nome, r, r ? strerror(errno) : "");
    struct drm_i915_gem_wait w = { .bo_handle = tgt, .timeout_ns = 2000000000 };
    r = ioctl(fd, DRM_IOCTL_I915_GEM_WAIT, &w);
    printf("attesa %s: %d (%s)\n", nome, r, r ? "NON FINITO" : "finito");
    return r;
}

int main(void)
{
    const char *dev[] = { "/dev/dri/renderD128", "/dev/dri/card0", "/dev/dri/card1" };
    fd = -1;
    for (int k = 0; k < 60 && fd < 0; k++) {
        for (int j = 0; j < 3 && fd < 0; j++) fd = open(dev[j], O_RDWR);
        if (fd < 0) sleep(1);
    }
    if (fd < 0) { printf("niente /dev/dri\n"); return 1; }
    uint32_t t = bo(4096);
    uint32_t *tp = map(t, 4096);
    memset(tp, 0, 4096);
    uint64_t a = 0x100000;
    uint32_t r1[] = { (0x20u << 23) | 2, (uint32_t)a, (uint32_t)(a >> 32), 0xC0FFEE01,         /* MI_STORE_DATA_IMM */
                      0x7A000004, (1u << 14), (uint32_t)(a + 8), 0, 0xC0FFEE02, 0,               /* PIPE_CONTROL write */
                      0x05000000, 0 };
    int rl1[] = { 1, 6 }; uint32_t d1[] = { 0, 8 };
    run(I915_EXEC_RENDER, t, r1, 12, "render", rl1, d1, 2);
    uint32_t r2[] = { (0x26u << 23) | 3, (uint32_t)(a + 16), 0, 0xC0FFEE03, 0, 0x05000000 };   /* MI_FLUSH_DW */
    r2[0] |= 1u << 14;
    int rl2[] = { 1 }; uint32_t d2[] = { 16 };
    run(I915_EXEC_BLT, t, r2, 6, "copia", rl2, d2, 1);
    struct drm_i915_gem_set_domain d = { .handle = t, .read_domains = I915_GEM_DOMAIN_CPU };
    ioctl(fd, DRM_IOCTL_I915_GEM_SET_DOMAIN, &d);
    printf("memoria: %08x %08x %08x %08x %08x -> %s\n", tp[0], tp[1], tp[2], tp[3], tp[4],
           tp[0] == 0xC0FFEE01 && tp[2] == 0xC0FFEE02 && tp[4] == 0xC0FFEE03 ? "PROVA GPU OK" : "PROVA GPU FALLITA");
    return 0;
}
