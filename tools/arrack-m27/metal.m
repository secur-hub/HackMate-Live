// Le schede che Metal offre su questo macOS.
#import <Metal/Metal.h>
int main(void) { @autoreleasepool { NSArray *l = MTLCopyAllDevices(); printf("schede Metal %lu\n", (unsigned long)l.count);
    for (id<MTLDevice> d in l) printf("%s metal3=%d mac2=%d\n", d.name.UTF8String, [d supportsFamily:MTLGPUFamilyMetal3], [d supportsFamily:MTLGPUFamilyMac2]); } return 0; }
