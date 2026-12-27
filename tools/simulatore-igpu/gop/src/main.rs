//! Driver UEFI della finta grafica Intel hml-igd (option ROM della scheda).
//!
//! Fa quello che fa il firmware di un NUC8 con la sua grafica: accende l'uscita (qui chiedendolo alla scheda con un
//! registro proprio, che imposta pipe, transcoder, uscita B e piano come li lascia il BIOS) e offre lo schermo ai
//! programmi UEFI con il protocollo GOP, con l'immagine nell'apertura della scheda (BAR2). Così il caricatore di
//! Anathema e macOS trovano lo schermo di avvio sulla grafica Intel stessa, come sul PC vero («boot pipe»).
//! Con la HD 620 (modello=kbl) l'uscita è il pannello interno di un portatile, 1920x1280 o la misura che la scheda dice
//! (pannello=, letta dal registro FW_MODESET); con device=0x1916 la stessa scheda si presenta come HD 520.
//! Nessuna libreria: le strutture UEFI che servono sono scritte qui (specifica UEFI 2.x).
#![no_std]
#![no_main]

use core::ffi::c_void;
use core::ptr::{null_mut, addr_of_mut};

type Handle = *mut c_void;
type Status = usize;
const SUCCESS: Status = 0;
const ERR: usize = 1 << 63;
const INVALID_PARAMETER: Status = ERR | 2;
const UNSUPPORTED: Status = ERR | 3;
const NOT_FOUND: Status = ERR | 14;

const WIDTH: u32 = 1920;
const HEIGHT: u32 = 1080;
const HEIGHT_KBL: u32 = 1280; // il pannello interno della HD 620
const FW_MODESET: u64 = 0x1F_FF00; // registro della scheda: «accendi l'uscita come il firmware» (vedi hml-igd.c)

#[repr(C)]
struct Guid(u32, u16, u16, [u8; 8]);
static PCI_IO_GUID: Guid = Guid(0x4cf5b200, 0x68b8, 0x4ca5, [0x9e, 0xec, 0xb2, 0x3e, 0x3f, 0x50, 0x02, 0x9a]);
static GOP_GUID: Guid = Guid(0x9042a9de, 0x23dc, 0x4a38, [0x96, 0xfb, 0x7a, 0xde, 0xd0, 0x80, 0x51, 0x6a]);

#[repr(C)]
struct TableHeader { signature: u64, revision: u32, header_size: u32, crc32: u32, reserved: u32 }

#[repr(C)]
struct BootServices {
    hdr: TableHeader,
    raise_tpl: usize, restore_tpl: usize,
    allocate_pages: usize, free_pages: usize, get_memory_map: usize,
    allocate_pool: extern "efiapi" fn(u32, usize, *mut *mut c_void) -> Status,
    free_pool: usize,
    create_event: usize, set_timer: usize, wait_for_event: usize, signal_event: usize, close_event: usize,
    check_event: usize,
    install_protocol_interface: extern "efiapi" fn(*mut Handle, *const Guid, u32, *mut c_void) -> Status,
    reinstall_protocol_interface: usize, uninstall_protocol_interface: usize,
    handle_protocol: extern "efiapi" fn(Handle, *const Guid, *mut *mut c_void) -> Status,
    reserved: usize, register_protocol_notify: usize, locate_handle: usize, locate_device_path: usize,
    install_configuration_table: usize,
    load_image: usize, start_image: usize, exit: usize, unload_image: usize, exit_boot_services: usize,
    get_next_monotonic_count: usize, stall: usize, set_watchdog_timer: usize,
    connect_controller: usize, disconnect_controller: usize,
    open_protocol: usize, close_protocol: usize, open_protocol_information: usize,
    protocols_per_handle: usize,
    locate_handle_buffer: extern "efiapi" fn(u32, *const Guid, *mut c_void, *mut usize, *mut *mut Handle) -> Status,
}

#[repr(C)]
struct SystemTable {
    hdr: TableHeader,
    firmware_vendor: *const u16, firmware_revision: u32,
    console_in_handle: Handle, con_in: usize, console_out_handle: Handle, con_out: usize,
    standard_error_handle: Handle, std_err: usize,
    runtime_services: usize,
    boot_services: *mut BootServices,
}

#[repr(C)]
struct PciAccess {
    read: extern "efiapi" fn(*mut PciIo, u32, u8, u64, usize, *mut c_void) -> Status,
    write: extern "efiapi" fn(*mut PciIo, u32, u8, u64, usize, *mut c_void) -> Status,
}
#[repr(C)]
struct PciConfigAccess {
    read: extern "efiapi" fn(*mut PciIo, u32, u32, usize, *mut c_void) -> Status,
    write: extern "efiapi" fn(*mut PciIo, u32, u32, usize, *mut c_void) -> Status,
}
#[repr(C)]
struct PciIo {
    poll_mem: usize, poll_io: usize,
    mem: PciAccess,
    io: PciAccess,
    pci: PciConfigAccess,
    copy_mem: usize, map: usize, unmap: usize, allocate_buffer: usize, free_buffer: usize, flush: usize,
    get_location: usize,
    attributes: extern "efiapi" fn(*mut PciIo, u32, u64, *mut u64) -> Status,
}
const PCI_WIDTH_U32: u32 = 2;
const PCI_ATTR_ENABLE: u32 = 2;           // EfiPciIoAttributeOperationEnable
const PCI_DEVICE_ENABLE: u64 = 0x700;     // IO | MEMORY | BUS_MASTER

#[repr(C)]
#[derive(Clone, Copy)]
struct PixelBitmask { r: u32, g: u32, b: u32, x: u32 }
#[repr(C)]
#[derive(Clone, Copy)]
struct ModeInfo {
    version: u32, hres: u32, vres: u32, pixel_format: u32, mask: PixelBitmask, pixels_per_scan_line: u32,
}
#[repr(C)]
struct Mode { max_mode: u32, mode: u32, info: *mut ModeInfo, size_of_info: usize, fb_base: u64, fb_size: usize }
#[repr(C)]
struct Gop {
    query_mode: extern "efiapi" fn(*mut Gop, u32, *mut usize, *mut *mut ModeInfo) -> Status,
    set_mode: extern "efiapi" fn(*mut Gop, u32) -> Status,
    blt: extern "efiapi" fn(*mut Gop, *mut u32, u32, usize, usize, usize, usize, usize, usize, usize) -> Status,
    mode: *mut Mode,
}

static mut BS: *mut BootServices = null_mut();
static mut ROWS: u32 = HEIGHT; // altezza dell'uscita: la decide efi_main dalla scheda trovata
static mut COLS: u32 = WIDTH; // larghezza dell'uscita
static mut PITCH: u32 = WIDTH; // punti per riga in memoria: righe di 64 byte (1366 -> 1376)
static mut INFO: ModeInfo = ModeInfo {
    version: 0, hres: WIDTH, vres: HEIGHT, pixel_format: 1, // PixelBlueGreenRedReserved8BitPerColor
    mask: PixelBitmask { r: 0, g: 0, b: 0, x: 0 }, pixels_per_scan_line: WIDTH,
};
static mut MODE: Mode = Mode { max_mode: 1, mode: 0, info: null_mut(), size_of_info: 0, fb_base: 0, fb_size: 0 };
static mut GOP: Gop = Gop { query_mode, set_mode, blt, mode: null_mut() };

unsafe fn fb() -> *mut u32 {
    (*addr_of_mut!(MODE)).fb_base as *mut u32
}

extern "efiapi" fn query_mode(_g: *mut Gop, n: u32, size: *mut usize, info: *mut *mut ModeInfo) -> Status {
    if n != 0 || size.is_null() || info.is_null() {
        return INVALID_PARAMETER;
    }
    unsafe {
        let mut p: *mut c_void = null_mut();
        // EfiBootServicesData = 4: chi chiama lo libera con FreePool
        if ((*BS).allocate_pool)(4, core::mem::size_of::<ModeInfo>(), &mut p) != SUCCESS {
            return ERR | 9;
        }
        *(p as *mut ModeInfo) = *addr_of_mut!(INFO);
        *info = p as *mut ModeInfo;
        *size = core::mem::size_of::<ModeInfo>();
    }
    SUCCESS
}

extern "efiapi" fn set_mode(_g: *mut Gop, n: u32) -> Status {
    if n != 0 {
        return UNSUPPORTED;
    }
    unsafe {
        let p = fb();
        for i in 0..(PITCH * ROWS) as usize {
            p.add(i).write_volatile(0);
        }
    }
    SUCCESS
}

#[allow(clippy::too_many_arguments)]
extern "efiapi" fn blt(_g: *mut Gop, buf: *mut u32, op: u32, sx: usize, sy: usize, dx: usize, dy: usize,
                       w: usize, h: usize, delta: usize) -> Status {
    let stride = if delta == 0 { w } else { delta / 4 };
    unsafe {
        let fh = ROWS as usize;
        let cols = COLS as usize;
        let fw = PITCH as usize;
        let v = fb();
        match op {
            0 => { // riempi il video con il primo pixel del buffer
                if buf.is_null() || dx + w > cols || dy + h > fh { return INVALID_PARAMETER; }
                let c = *buf;
                for y in 0..h { for x in 0..w { v.add((dy + y) * fw + dx + x).write_volatile(c); } }
            }
            1 => { // video -> buffer
                if buf.is_null() || sx + w > cols || sy + h > fh { return INVALID_PARAMETER; }
                for y in 0..h { for x in 0..w {
                    *buf.add((dy + y) * stride + dx + x) = v.add((sy + y) * fw + sx + x).read_volatile();
                } }
            }
            2 => { // buffer -> video
                if buf.is_null() || dx + w > cols || dy + h > fh { return INVALID_PARAMETER; }
                for y in 0..h { for x in 0..w {
                    v.add((dy + y) * fw + dx + x).write_volatile(*buf.add((sy + y) * stride + sx + x));
                } }
            }
            3 => { // video -> video (anche sovrapposti)
                if sx + w > cols || sy + h > fh || dx + w > cols || dy + h > fh { return INVALID_PARAMETER; }
                let rows: &mut dyn Iterator<Item = usize> = if dy > sy { &mut (0..h).rev() } else { &mut (0..h) };
                for y in rows {
                    if dx > sx {
                        for x in (0..w).rev() { v.add((dy + y) * fw + dx + x).write_volatile(v.add((sy + y) * fw + sx + x).read_volatile()); }
                    } else {
                        for x in 0..w { v.add((dy + y) * fw + dx + x).write_volatile(v.add((sy + y) * fw + sx + x).read_volatile()); }
                    }
                }
            }
            _ => return INVALID_PARAMETER,
        }
    }
    SUCCESS
}

unsafe fn cfg32(pci: *mut PciIo, off: u32) -> u32 {
    let mut v: u32 = 0;
    ((*pci).pci.read)(pci, PCI_WIDTH_U32, off, 1, &mut v as *mut u32 as *mut c_void);
    v
}

#[no_mangle]
pub extern "efiapi" fn efi_main(_image: Handle, st: *mut SystemTable) -> Status {
    unsafe {
        BS = (*st).boot_services;
        let bs = &*BS;
        let mut n: usize = 0;
        let mut handles: *mut Handle = null_mut();
        if (bs.locate_handle_buffer)(2, &PCI_IO_GUID, null_mut(), &mut n, &mut handles) != SUCCESS {
            return NOT_FOUND;
        }
        for i in 0..n {
            let h = *handles.add(i);
            let mut p: *mut c_void = null_mut();
            if (bs.handle_protocol)(h, &PCI_IO_GUID, &mut p) != SUCCESS {
                continue;
            }
            let pci = p as *mut PciIo;
            let id = cfg32(pci, 0);
            // Iris Plus 655 (NUC8), HD 530 (modello=skl) o HD 620 (modello=kbl)
            if id != 0x3EA5_8086 && id != 0x1912_8086 && id != 0x5916_8086 && id != 0x1916_8086 {
                continue;
            }
            ((*pci).attributes)(pci, PCI_ATTR_ENABLE, PCI_DEVICE_ENABLE, null_mut());
            if id == 0x5916_8086 || id == 0x1916_8086 {
                // la misura del pannello, se la scheda la dice (altrimenti 1920x1280 come prima)
                let mut size: u32 = 0;
                ((*pci).mem.read)(pci, PCI_WIDTH_U32, 0, FW_MODESET, 1, &mut size as *mut u32 as *mut c_void);
                let (w, h) = if size >> 16 >= 64 && size & 0xffff >= 64 { (size >> 16, size & 0xffff) } else { (WIDTH, HEIGHT_KBL) };
                COLS = w;
                ROWS = h;
                PITCH = (w * 4).div_ceil(64) * 16;
                let info = addr_of_mut!(INFO);
                (*info).hres = w;
                (*info).vres = h;
                (*info).pixels_per_scan_line = PITCH;
            }
            // BAR2: l'apertura (64 bit), dove sta l'immagine
            let lo = cfg32(pci, 0x18) as u64 & !0xF;
            let hi = cfg32(pci, 0x1C) as u64;
            let base = (hi << 32) | lo;
            if base == 0 {
                return NOT_FOUND;
            }
            // la scheda accende l'uscita come il firmware (pipe A, uscita del monitor, piano lineare XRGB su GGTT 0)
            let mut req: u32 = (COLS << 16) | ROWS;
            ((*pci).mem.write)(pci, PCI_WIDTH_U32, 0, FW_MODESET, 1, &mut req as *mut u32 as *mut c_void);
            let mode = addr_of_mut!(MODE);
            (*mode).info = addr_of_mut!(INFO);
            (*mode).size_of_info = core::mem::size_of::<ModeInfo>();
            (*mode).fb_base = base;
            (*mode).fb_size = (PITCH * ROWS * 4) as usize;
            let gop = addr_of_mut!(GOP);
            (*gop).mode = mode;
            set_mode(gop, 0);
            let mut handle = h;
            return (bs.install_protocol_interface)(&mut handle, &GOP_GUID, 0, gop as *mut c_void);
        }
        NOT_FOUND
    }
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    loop {}
}
