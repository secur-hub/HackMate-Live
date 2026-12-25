# Proposta per l'autore di IOAudioHDA (testo in inglese, da aprire a mano)

Testo pronto da incollare in una issue (o nella descrizione di una pull request) su
https://github.com/chris1111/IOAudioHDA. **Non è stato inviato**: lo apre a mano il proprietario, se vuole. La correzione
è in `tools/ricerca-igpu/ioaudiohda-grafica.patch` (la parte dopo l'intestazione si incolla come diff).

---

**Title:** Intel HDMI/DP audio skipped when the Intel graphics driver starts after IOAudioHDA ("no Intel graphics found, no wait")

**Body:**

Hi, and thanks for IOAudioHDA.

I have been testing IOAudioHDA 2.0.0 for HDMI/DisplayPort audio on Intel graphics (Skylake / Kaby Lake / Coffee
Lake, codec `8086:280b` at address 2, controller `8086:a170` / `9d71` / `9dc8`) on a setup where the Intel graphics
driver is loaded late: macOS 27 on a PC booted with the Anathema loader, where the Intel framebuffer driver comes from
the kext collection and takes a long time to start (in our virtual machine tests the Intel graphics device stays
"busy" for about 90 s after boot, and the first `AppleIntelFramebuffer` shows up well after IOAudioHDA has grafted onto
IOAudioFamily).

**What happens**

- `waitForIntelGraphics()` calls `hasIntelGraphics()` once, which looks for the Intel display controller with
  `IOService::getMatchingServices(serviceMatching("IOPCIDevice"))`.
- `getMatchingServices()` only returns services whose matching has completed. While the Intel graphics driver is still
  being matched/started, the graphics `IOPCIDevice` (`00:02.0`) is not returned, so IOAudioHDA concludes there are no
  Intel graphics: `IOAudioHDAGraphicsWait = "no Intel graphics found, no wait"`.
- It then resets the controller immediately, reads the HDMI pins before the display driver has turned the display audio
  on, and `hasIntelFramebuffer()` is still false, so the HDMI codec is skipped:
  `Intel HDMI codec skipped: no Intel display ... no output path, detection only`.

With an extra (dummy) Intel display-class PCI device that gets registered early, the same build waits for the
framebuffer as intended (`Intel framebuffer after 8 s, reset 2 s later`), creates the "HDMI" output, routes it to pin
0x05 from `audio-codec-info`, and `afplay` plays through the display. So the rest of the HDMI logic works; only the
graphics lookup is too early.

**Proposed fix** (small, Intel-only, no change when the graphics are already up)

1. Look for the Intel display controller first among the siblings of the HDA controller in the IOService plane
   (`pciDevice->getProvider()->getChildIterator(gIOServicePlane)`), checking the `vendor-id` / `class-code` properties
   that IOPCIFamily sets when it creates the nub. On Intel platforms the graphics (`00:02.0`) and the HDA controller
   (`00:1f.3`, `00:1b.0` or `00:03.0`) are on the same root bus, and the nub is attached there before it is registered
   or matched. The existing registry-wide `getMatchingServices()` lookup stays as a fallback.
   `hasIntelGraphics()` and `findIntelGraphics()` (used for the Gen9 power-well read) share this lookup, so they become
   member functions (they need `pciDevice`).
2. While no framebuffer has appeared yet but the Intel graphics device is still busy (`getBusyState() != 0`, i.e. its
   driver is being matched or started), keep waiting beyond the 30 s limit, up to 120 s. The 30 s limit still applies
   when the graphics are idle without a framebuffer (displays on another GPU). The `IOAudioHDAGraphicsWait` text says
   when the driver was still starting.

The patch is against v2.0.0 (`69160c3`), two files, about 70 lines: `IOAudioHDAController.hpp` and
`IOAudioHDAHDMI.cpp`. I can open it as a pull request if you prefer.

**Tested so far** (virtual machine only, not yet on real hardware): QEMU with an emulated Intel graphics device and an
emulated Intel HDMI codec (`8086:280b`) on an emulated `8086:a170` controller, macOS 27 with the Intel framebuffer
drivers from macOS 26. Without the patch: `no Intel graphics found, no wait` and no output. With the patch, and no dummy
device:

```
IOAudioHDA: graphics wait: Intel framebuffer after 8 s (graphics driver was still starting), reset 10 s later
IOAudioHDA: IOAudioHDAExtraOutputs HDMI: codec 2: DAC 0x02 -> Pin 0x05
IOAudioHDA: audio engines active (output)
IOAudioHDA: IOAudioHDADisplayAudio port 5 pipe 1 (HDMI): codec 2 pin 0x05 DAC 0x02, 1 device, device 0x00, sense 0x80000000
```

The "HDMI" output shows up in Core Audio, `afplay` plays a 1 kHz test tone and the tone reaches the emulated display
at 1000 Hz. On a normal macOS boot (graphics driver already up) the new lookup finds the same device as before and the
timing does not change.

Note on the build: I built it with upstream LLVM clang against the macOS SDK `Kernel.framework` headers (not with
Xcode and `build.tool`), so please give it a build check with `build.tool`. The patch itself only uses `IOService` /
`IORegistryEntry` calls that are in every kernel since macOS 11 (`getProvider`, `getChildIterator`, `getProperty`,
`getBusyState`).

Thanks!
