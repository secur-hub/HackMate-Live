// Le schede con Metal di questo Mac, una per riga. LGPL-2.1 o successiva.
#import <Metal/Metal.h>
int main(void) { @autoreleasepool {
    NSArray *d = MTLCopyAllDevices(); if (!d.count) puts("nessuna scheda con Metal");
    for (id<MTLDevice> x in d) printf("%s, Metal3 %d, Mac2 %d, argomenti livello %lu, BC %d, memoria %llu MB\n", x.name.UTF8String, [x supportsFamily:MTLGPUFamilyMetal3], [x supportsFamily:MTLGPUFamilyMac2], (unsigned long)x.argumentBuffersSupport + 1, x.supportsBCTextureCompression, x.recommendedMaxWorkingSetSize >> 20);
} return 0; }
