/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 John Knipper
 * Check the native Vulkan loader before starting a separate Chromium session.
 * Extension names describe potential APIs, never a successful decode.
 */
#ifdef __AROS__
#include <proto/debug.h>
#define TRACE(...) KPrintF((CONST_STRPTR)__VA_ARGS__)
#else
#define TRACE(...) ((void)0)
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan_core.h>
extern VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(
    VkInstance instance, const char *name);

static int has(const VkExtensionProperties *props, uint32_t count, const char *name)
{
    for (uint32_t i = 0; i < count; ++i)
        if (!strcmp(props[i].extensionName, name)) return 1;
    return 0;
}

#define PROC(fn) ((PFN_##fn)vkGetInstanceProcAddr(instance, #fn))

static int inspect_device(VkInstance instance, VkPhysicalDevice device)
{
    PFN_vkGetPhysicalDeviceProperties properties = PROC(vkGetPhysicalDeviceProperties);
    PFN_vkGetPhysicalDeviceQueueFamilyProperties queues = PROC(vkGetPhysicalDeviceQueueFamilyProperties);
    PFN_vkEnumerateDeviceExtensionProperties extensions = PROC(vkEnumerateDeviceExtensionProperties);
    VkPhysicalDeviceProperties p = {0};
    uint32_t nq = 0, ne = 0;
    int graphics = 0, decode = 0, eligible = 0;
    if (!properties || !queues || !extensions) return 0;
    properties(device, &p);
    TRACE("[GPU1] device=%s vendor=%lx type=%lu\n", p.deviceName,
          (ULONG)p.vendorID, (ULONG)p.deviceType);
    printf("GPU1 name=%s vendor=%04x device=%04x type=%d api=%u.%u\n",
           p.deviceName, p.vendorID, p.deviceID, p.deviceType,
           VK_VERSION_MAJOR(p.apiVersion), VK_VERSION_MINOR(p.apiVersion));
    queues(device, &nq, NULL);
    if (!nq || nq > 1024 || extensions(device, NULL, &ne, NULL) != VK_SUCCESS ||
        !ne || ne > 4096) return 0;
    VkQueueFamilyProperties *q = calloc(nq, sizeof(*q));
    VkExtensionProperties *e = calloc(ne, sizeof(*e));
    if (!q || !e) goto done;
    queues(device, &nq, q);
    if (extensions(device, NULL, &ne, e) != VK_SUCCESS) goto done;
    for (uint32_t i = 0; i < nq; ++i) {
        if (!q[i].queueCount) continue;
        graphics |= !!(q[i].queueFlags & VK_QUEUE_GRAPHICS_BIT);
        decode |= !!(q[i].queueFlags & VK_QUEUE_VIDEO_DECODE_BIT_KHR);
    }
    int swap = has(e, ne, "VK_KHR_swapchain");
    /* Honeykrisp exposes Mesa's vendor ID. A Mesa vendor ID alone also
     * admits unrelated devices, including software Vulkan drivers. */
    VkPhysicalDeviceDriverProperties driver = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES
    };
    VkPhysicalDeviceProperties2 details = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext = &driver
    };
    PFN_vkGetPhysicalDeviceProperties2 get2 = PROC(vkGetPhysicalDeviceProperties2);
    if (get2 && p.apiVersion >= VK_API_VERSION_1_1 &&
        (p.apiVersion >= VK_API_VERSION_1_2 || has(e, ne, "VK_KHR_driver_properties")))
        get2(device, &details);
    printf("GPU1 driver=%u name=%s\n", (unsigned)driver.driverID, driver.driverName);
    int apple = p.vendorID == 0x106b ||
                (p.vendorID == VK_VENDOR_ID_MESA &&
                 driver.driverID == VK_DRIVER_ID_MESA_HONEYKRISP);
    eligible = apple && p.apiVersion >= VK_API_VERSION_1_1 &&
               (p.deviceType == VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU ||
                p.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU) && graphics && swap;
    printf("GPU1 graphics=%d swapchain=%d eligible=%d\n", graphics, swap, eligible);
    printf("VIDEO1 vk_queue=%d video=%d decode=%d h264=%d h265=%d vp9=%d av1=%d\n",
           decode, has(e, ne, "VK_KHR_video_queue"), has(e, ne, "VK_KHR_video_decode_queue"),
           has(e, ne, "VK_KHR_video_decode_h264"), has(e, ne, "VK_KHR_video_decode_h265"),
           has(e, ne, "VK_KHR_video_decode_vp9"), has(e, ne, "VK_KHR_video_decode_av1"));
done:
    free(e);
    free(q);
    return eligible;
}

int main(void)
{
    VkInstance instance = VK_NULL_HANDLE;
    PFN_vkEnumerateInstanceVersion version = PROC(vkEnumerateInstanceVersion);
    PFN_vkCreateInstance create = PROC(vkCreateInstance);
    uint32_t api = 0, count = 0;
    const char *names[] = {"VK_KHR_surface", "VK_AROS_surface"};
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                             .apiVersion = VK_API_VERSION_1_1};
    VkInstanceCreateInfo info = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
                                 .pApplicationInfo = &app, .enabledExtensionCount = 2,
                                 .ppEnabledExtensionNames = names};
    int ready = 0;
    TRACE("[GPU1] checking Vulkan loader\n");
    if (!version || version(&api) != VK_SUCCESS) api = 0;
    if (api >= VK_API_VERSION_1_2)
        app.apiVersion = VK_API_VERSION_1_2;
    if (api < VK_API_VERSION_1_1 || !create ||
        create(&info, NULL, &instance) != VK_SUCCESS) {
        TRACE("[GPU1] native_candidate=0 stage=instance\n");
        puts("GPU1 unavailable Vulkan 1.1 + VK_AROS_surface");
        return 10;
    }
    PFN_vkDestroyInstance destroy = PROC(vkDestroyInstance);
    PFN_vkEnumeratePhysicalDevices enumerate = PROC(vkEnumeratePhysicalDevices);
    if (destroy && enumerate && vkGetInstanceProcAddr(instance, "vkCreateAROSSurfaceAROS") &&
        enumerate(instance, &count, NULL) == VK_SUCCESS && count && count <= 1024) {
        VkPhysicalDevice *devices = calloc(count, sizeof(*devices));
        if (devices && enumerate(instance, &count, devices) == VK_SUCCESS)
            for (uint32_t i = 0; i < count; ++i)
                ready |= inspect_device(instance, devices[i]);
        free(devices);
    }
    if (destroy) destroy(instance, NULL);
    TRACE("[GPU1] native_candidate=%ld\n", (LONG)ready);
    printf("GPU1 native_candidate=%d\n", ready);
    return ready ? 0 : 10;
}
