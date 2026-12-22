# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
import base64
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import tempfile
import unittest

PROBES = Path(__file__).resolve().parents[1] / "ports/156/probes"


class GpuVideo(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required to verify key frames")
    def test_decoded_pixels(self):
        page = (PROBES / "gpu-video.html").read_text(encoding="ascii")
        vectors = dict(re.findall(r'"((?:vp09|avc1)[.\w]+)":"([^"]+)"', page))
        self.assertEqual(set(vectors), {"vp09.00.10.08", "avc1.42c01e"})
        for codec, payload in vectors.items():
            with self.subTest(codec=codec):
                data = base64.b64decode(payload, validate=True)
                fmt = "h264"
                if codec.startswith("vp09"):
                    fmt = "ivf"
                    data = struct.pack("<4sHH4sHHIIIIIQ", b"DKIF", 0, 32, b"VP90",
                                       64, 64, 1, 1, 1, 0, len(data), 0) + data
                else:
                    self.assertEqual(data[5:8].hex(), codec.split(".")[1])
                pixels = subprocess.check_output([
                    "ffmpeg", "-v", "error", "-f", fmt, "-i", "pipe:0",
                    "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"
                ], input=data)
                self.assertEqual(len(pixels), 64 * 64 * 3)
                self.assertGreater(min(pixels[::3]), 200)
                self.assertLess(max(pixels[1::3]), 48)
                self.assertLess(max(pixels[2::3]), 48)

    def test_serial_separates_render_and_decode(self):
        checker = runpy.run_path(str(PROBES.parent / "check-gpu-video.py"))
        analyze = checker["analyze"]
        lines = ["GPU1 START secure=true"]
        for kind in ("webgl", "webgl2"):
            lines += [f"GPU1 {kind} renderer=ANGLE (Mesa, Vulkan Apple M1, Honeykrisp)",
                      f"GPU1 {kind} shader=pass"]
        for codec in checker["CODECS"]:
            for pref in checker["PREFS"]:
                pixels = ("frames=0 pixels=none texture=none error=OperationError"
                          if pref == "prefer-hardware" else
                          "frames=1 pixels=pass texture=pass error=none")
                lines.append(f"VIDEO1 codec={codec} pref={pref} {pixels}")
        lines.append("GPU1 DONE")
        log = "\n".join("[CEF-BROWSER] console " + line for line in lines)
        result = analyze(log)
        self.assertTrue(all(result["webgl"].values()))
        self.assertEqual(result["uploads"], 4)
        self.assertEqual(result["hardware_preference_pixels"], 0)
        self.assertFalse(analyze(log.replace("Honeykrisp", "SwiftShader"))["webgl"]["webgl"])
        self.assertFalse(analyze(log.replace("GPU1 DONE", "GPU1 stopped"))["page_complete"])
        self.assertFalse(analyze(log + "\n[exec] ALERT")["page_complete"])
        self.assertFalse(analyze(log + "\n" + log)["page_complete"])
        self.assertEqual(analyze(log.replace("texture=pass", "texture=none"))["uploads"], 0)
        refused = analyze("[CEF-BROWSER] load error -102 tick=2")
        self.assertFalse(refused["page_complete"])
        self.assertEqual(refused["load_errors"], ["-102"])

    def test_native_selection(self):
        headers = Path(os.environ.get("SDK", "/usr")) / "include"
        if not (headers / "vulkan/vulkan_core.h").is_file():
            self.skipTest("set SDK to the AROS Developer directory for Vulkan headers")
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for name in ("vulkan", "vk_video"):
                (root / name).symlink_to(headers.resolve() / name)
            source = root / "test.c"
            source.write_text(MOCK, encoding="ascii")
            program = root / "test"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", root, "-I", PROBES, source, "-o", program], check=True)
            result = subprocess.check_output([program], text=True)
            self.assertEqual(result.count("native_candidate=1"), 2)
            self.assertIn("decode=0", result)


MOCK = r"""
#define main probe
#include "GPUCaps.c"
#undef main
#include <assert.h>

enum { APPLE, HONEYKRISP, MESA_OTHER, MESA_NO_DRIVER, CPU, WRONG_VENDOR, OLD_API, NO_QUEUE, NO_SWAP, NO_WSI, INCOMPLETE };
static int mode, live;
static VkResult version(uint32_t *v) { *v = VK_API_VERSION_1_2; return VK_SUCCESS; }
static VkResult create(const VkInstanceCreateInfo *info, const VkAllocationCallbacks *a,
                       VkInstance *inst) {
    assert(!a && !live && info->enabledExtensionCount == 2);
    assert(!strcmp(info->ppEnabledExtensionNames[1], "VK_AROS_surface"));
    *inst = (VkInstance)&live;
    live = 1;
    return VK_SUCCESS;
}
static void destroy(VkInstance inst, const VkAllocationCallbacks *a) {
    assert(!a && inst == (VkInstance)&live && live);
    live = 0;
}
static VkResult enumerate(VkInstance inst, uint32_t *count, VkPhysicalDevice *out) {
    assert(inst && live);
    *count = 1;
    if (out) *out = (VkPhysicalDevice)&live;
    return VK_SUCCESS;
}
static void properties(VkPhysicalDevice dev, VkPhysicalDeviceProperties *p) {
    assert(dev && live);
    p->vendorID = mode == WRONG_VENDOR ? 1 :
        (mode >= HONEYKRISP && mode <= CPU ? VK_VENDOR_ID_MESA : 0x106b);
    p->deviceType = mode == CPU ? VK_PHYSICAL_DEVICE_TYPE_CPU :
                                  VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU;
    p->apiVersion = mode == OLD_API ? VK_API_VERSION_1_0 :
                    p->vendorID == VK_VENDOR_ID_MESA ? VK_API_VERSION_1_4 : VK_API_VERSION_1_1;
}
static void properties2(VkPhysicalDevice dev, VkPhysicalDeviceProperties2 *p) {
    assert(p->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2);
    properties(dev, &p->properties);
    VkPhysicalDeviceDriverProperties *d = p->pNext;
    assert(d && d->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES);
    d->driverID = mode == MESA_OTHER ? VK_DRIVER_ID_MESA_LLVMPIPE :
                                       VK_DRIVER_ID_MESA_HONEYKRISP;
}
static void queues(VkPhysicalDevice dev, uint32_t *count, VkQueueFamilyProperties *q) {
    assert(dev && live);
    *count = 1;
    if (q) {
        q->queueCount = mode == NO_QUEUE ? 0 : 1;
        q->queueFlags = VK_QUEUE_GRAPHICS_BIT;
    }
}
static VkResult extensions(VkPhysicalDevice dev, const char *layer, uint32_t *count,
                           VkExtensionProperties *out) {
    assert(dev && !layer && live);
    *count = 1;
    if (out) {
        if (mode == INCOMPLETE) return VK_INCOMPLETE;
        strcpy(out->extensionName, mode == NO_SWAP ? "VK_OTHER" : "VK_KHR_swapchain");
    }
    return VK_SUCCESS;
}
PFN_vkVoidFunction vkGetInstanceProcAddr(VkInstance inst, const char *name) {
    assert(!!inst == live);
#define PROC_IF(n, f) if (!strcmp(name, #n)) return (PFN_vkVoidFunction)f
    PROC_IF(vkEnumerateInstanceVersion, version);
    PROC_IF(vkCreateInstance, create);
    PROC_IF(vkDestroyInstance, destroy);
    PROC_IF(vkEnumeratePhysicalDevices, enumerate);
    PROC_IF(vkGetPhysicalDeviceProperties, properties);
    if (mode != MESA_NO_DRIVER) { PROC_IF(vkGetPhysicalDeviceProperties2, properties2); }
    PROC_IF(vkGetPhysicalDeviceQueueFamilyProperties, queues);
    PROC_IF(vkEnumerateDeviceExtensionProperties, extensions);
    if (mode != NO_WSI) { PROC_IF(vkCreateAROSSurfaceAROS, destroy); }
    return NULL;
}
int main(void) {
    for (mode = APPLE; mode <= INCOMPLETE; ++mode) {
        assert(probe() == (mode == APPLE || mode == HONEYKRISP ? 0 : 10));
        assert(!live);
    }
    return 0;
}
"""
