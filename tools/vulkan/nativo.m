// MoltenVK senza Wine: istanza, scheda, memoria.   nativo LIBMOLTENVK.DYLIB     LGPL-2.1 o successiva.
#import <Metal/Metal.h>
#include <dlfcn.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#define F(i, n) PFN_##n n = (PFN_##n)gipa(i, #n)
int main(int argc, char **argv) { @autoreleasepool { setvbuf(stdout, NULL, _IONBF, 0);
    id<MTLDevice> d = MTLCreateSystemDefaultDevice(); if (!d) { puts("nessuna scheda con Metal"); return 1; }
    MTLResourceOptions o[] = {MTLResourceStorageModeShared, MTLResourceStorageModeManaged, MTLResourceStorageModePrivate}; const char *t[] = {"condivisa", "gestita", "privata"};
    printf("%s:", d.name.UTF8String); for (int i = 0; i < 3; i++) { MTLSizeAndAlign a = [d heapBufferSizeAndAlignWithLength:65536 options:o[i]]; printf(" %s %lu/%lu", t[i], (unsigned long)a.size, (unsigned long)a.align); } puts("  (misura e allineamento che Metal dichiara per 65536 byte in un heap)");
    void *l = argc > 1 ? dlopen(argv[1], RTLD_NOW) : NULL; if (!l) { printf("non si apre: %s\n", dlerror()); return 1; }
    PFN_vkGetInstanceProcAddr gipa = (PFN_vkGetInstanceProcAddr)dlsym(l, "vkGetInstanceProcAddr"); F(NULL, vkCreateInstance);
    VkInstance in; VkApplicationInfo app = {VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_1};
    VkResult r = vkCreateInstance(&(VkInstanceCreateInfo){VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app}, NULL, &in); printf("istanza %d\n", r); if (r) return 1;
    F(in, vkEnumeratePhysicalDevices); F(in, vkGetPhysicalDeviceProperties); F(in, vkGetPhysicalDeviceMemoryProperties); F(in, vkCreateDevice); F(in, vkCreateBuffer); F(in, vkGetBufferMemoryRequirements); F(in, vkAllocateMemory); F(in, vkGetPhysicalDeviceExternalBufferProperties);
    uint32_t n = 1; VkPhysicalDevice p; vkEnumeratePhysicalDevices(in, &n, &p); VkPhysicalDeviceProperties q; vkGetPhysicalDeviceProperties(p, &q); printf("scheda %s, Vulkan %u.%u.%u, driver %#x\n", q.deviceName, VK_API_VERSION_MAJOR(q.apiVersion), VK_API_VERSION_MINOR(q.apiVersion), VK_API_VERSION_PATCH(q.apiVersion), q.driverVersion);
    float uno = 1; VkDevice dev; const char *e[] = {"VK_EXT_external_memory_host"};
    r = vkCreateDevice(p, &(VkDeviceCreateInfo){VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1, .pQueueCreateInfos = &(VkDeviceQueueCreateInfo){VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 1, .pQueuePriorities = &uno}, .enabledExtensionCount = 1, .ppEnabledExtensionNames = e}, NULL, &dev); printf("dispositivo %d\n", r); if (r) return 1;
    VkExternalMemoryBufferCreateInfo x = {VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_BUFFER_CREATE_INFO, .handleTypes = VK_EXTERNAL_MEMORY_HANDLE_TYPE_HOST_ALLOCATION_BIT_EXT}; int male = 0;
    for (int k = 0; k < 2; k++) { VkBuffer b; VkMemoryRequirements m = {0}; VkDeviceMemory mem;
        r = vkCreateBuffer(dev, &(VkBufferCreateInfo){VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .pNext = k ? &x : NULL, .size = 65536, .usage = VK_BUFFER_USAGE_VERTEX_BUFFER_BIT}, NULL, &b); printf("buffer %s: %d", k ? "per memoria del programma (32 bit)" : "normale", r);
        if (!r) { vkGetBufferMemoryRequirements(dev, b, &m); VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(p, &mp); uint32_t i = 0; while (i < mp.memoryTypeCount && !((mp.memoryTypes[i].propertyFlags & 6) == 6 && (m.memoryTypeBits >> i & 1))) i++;
            r = vkAllocateMemory(dev, &(VkMemoryAllocateInfo){VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = m.size, .memoryTypeIndex = i}, NULL, &mem); printf(", chiede %llu byte, memoria %d", m.size, r); }
        puts(""); male |= r != 0; }
    puts(male ? "NO" : "ok"); return male; } }
