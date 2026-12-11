//! F4.1 DRM/dumb-buffer acceptance fixture.
//!
//! Opens `/dev/dri/card0`, reads VERSION/GET_CAP/GETRESOURCES/GETCONNECTOR,
//! creates a 256x128 `XRGB8888` dumb buffer, maps it `MAP_SHARED` with
//! `PROT_READ|PROT_WRITE`, fills a recognizable pattern, adds an `ADDFB2`
//! framebuffer, enables the mock CRTC, performs a synchronous `PAGE_FLIP`,
//! then disables scanout, removes the framebuffer, unmaps and destroys the
//! dumb buffer.
//!
//! Markers consumed by `qemu/drm-smoke.py`:
//! `drm: version ok`, `drm: dumb ok`, `drm: map ok`, `drm: flip ok`,
//! `drm: ok`. A failed step prints `drm: fail step=<n>` and exits 1.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail(0)
}

const SYS_WRITE: u64 = 1;
const SYS_CLOSE: u64 = 3;
const SYS_MMAP: u64 = 9;
const SYS_MUNMAP: u64 = 11;
const SYS_IOCTL: u64 = 16;
const SYS_EXIT: u64 = 60;
const SYS_OPENAT: u64 = 257;

const AT_FDCWD: i64 = -100;
const O_RDWR: u64 = 2;

const PROT_READ: u64 = 1;
const PROT_WRITE: u64 = 2;
const MAP_SHARED: u64 = 0x01;

const DRM_IOCTL_VERSION: u64 = 0xc040_6400;
const DRM_IOCTL_GET_CAP: u64 = 0xc010_640c;
const DRM_IOCTL_MODE_GETRESOURCES: u64 = 0xc040_64a0;
const DRM_IOCTL_MODE_GETCONNECTOR: u64 = 0xc050_64a7;
const DRM_IOCTL_MODE_SETCRTC: u64 = 0xc068_64a2;
const DRM_IOCTL_MODE_RMFB: u64 = 0xc004_64af;
const DRM_IOCTL_MODE_PAGE_FLIP: u64 = 0xc018_64b0;
const DRM_IOCTL_MODE_CREATE_DUMB: u64 = 0xc020_64b2;
const DRM_IOCTL_MODE_MAP_DUMB: u64 = 0xc010_64b3;
const DRM_IOCTL_MODE_DESTROY_DUMB: u64 = 0xc004_64b4;
const DRM_IOCTL_MODE_ADDFB2: u64 = 0xc068_64b8;

const DRM_CAP_DUMB_BUFFER: u64 = 0x1;
const DRM_FORMAT_XRGB8888: u32 = 0x3432_5258;
const DRM_MODE_CONNECTED: u32 = 1;
const DRM_MODE_CONNECTOR_VIRTUAL: u32 = 15;
const MOCK_CRTC_ID: u32 = 1;
const MOCK_CONNECTOR_ID: u32 = 1;

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmVersion {
    version_major: i32,
    version_minor: i32,
    version_patchlevel: i32,
    name_len: u64,
    name: u64,
    date_len: u64,
    date: u64,
    desc_len: u64,
    desc: u64,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmGetCap {
    capability: u64,
    value: u64,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmModeCardRes {
    fb_id_ptr: u64,
    crtc_id_ptr: u64,
    connector_id_ptr: u64,
    encoder_id_ptr: u64,
    count_fbs: u32,
    count_crtcs: u32,
    count_connectors: u32,
    count_encoders: u32,
    min_width: u32,
    max_width: u32,
    min_height: u32,
    max_height: u32,
}

#[repr(C)]
#[derive(Clone, Copy)]
struct DrmModeModeInfo {
    clock: u32,
    hdisplay: u16,
    hsync_start: u16,
    hsync_end: u16,
    htotal: u16,
    hskew: u16,
    vdisplay: u16,
    vsync_start: u16,
    vsync_end: u16,
    vtotal: u16,
    vscan: u16,
    vrefresh: u32,
    flags: u32,
    type_: u32,
    name: [u8; 32],
}

impl Default for DrmModeModeInfo {
    fn default() -> Self {
        Self {
            clock: 0,
            hdisplay: 0,
            hsync_start: 0,
            hsync_end: 0,
            htotal: 0,
            hskew: 0,
            vdisplay: 0,
            vsync_start: 0,
            vsync_end: 0,
            vtotal: 0,
            vscan: 0,
            vrefresh: 0,
            flags: 0,
            type_: 0,
            name: [0u8; 32],
        }
    }
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmModeGetConnector {
    encoders_ptr: u64,
    modes_ptr: u64,
    props_ptr: u64,
    prop_values_ptr: u64,
    count_modes: u32,
    count_props: u32,
    count_encoders: u32,
    encoder_id: u32,
    connector_id: u32,
    connector_type: u32,
    connector_type_id: u32,
    connection: u32,
    mm_width: u32,
    mm_height: u32,
    subpixel: u32,
    pad: u32,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DumbBuffer {
    height: u32,
    width: u32,
    bpp: u32,
    flags: u32,
    handle: u32,
    pitch: u32,
    size: u64,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmModeMapDumb {
    handle: u32,
    pad: u32,
    offset: u64,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmModeDestroyDumb {
    handle: u32,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmModeFbCmd2 {
    fb_id: u32,
    width: u32,
    height: u32,
    pixel_format: u32,
    flags: u32,
    handles: [u32; 4],
    pitches: [u32; 4],
    offsets: [u32; 4],
    modifier: [u64; 4],
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmModeCrtc {
    set_connectors_ptr: u64,
    count_connectors: u32,
    crtc_id: u32,
    fb_id: u32,
    x: u32,
    y: u32,
    gamma_size: u32,
    mode_valid: u32,
    mode: DrmModeModeInfo,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct DrmModeCrtcPageFlip {
    crtc_id: u32,
    fb_id: u32,
    flags: u32,
    reserved: u32,
    user_data: u64,
}

const _: () = assert!(core::mem::size_of::<DrmVersion>() == 64);
const _: () = assert!(core::mem::size_of::<DrmGetCap>() == 16);
const _: () = assert!(core::mem::size_of::<DrmModeCardRes>() == 64);
const _: () = assert!(core::mem::size_of::<DrmModeModeInfo>() == 68);
const _: () = assert!(core::mem::size_of::<DrmModeGetConnector>() == 80);
const _: () = assert!(core::mem::size_of::<DumbBuffer>() == 32);
const _: () = assert!(core::mem::size_of::<DrmModeMapDumb>() == 16);
const _: () = assert!(core::mem::size_of::<DrmModeDestroyDumb>() == 4);
const _: () = assert!(core::mem::size_of::<DrmModeFbCmd2>() == 104);
const _: () = assert!(core::mem::size_of::<DrmModeCrtc>() == 104);
const _: () = assert!(core::mem::size_of::<DrmModeCrtcPageFlip>() == 24);

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    let fd = sys_openat(AT_FDCWD, b"/dev/dri/card0\0", O_RDWR, 0);
    if fd < 0 {
        fail(1);
    }

    // VERSION: the driver must identify itself and report major >= 1.
    let mut name = [0u8; 32];
    let mut date = [0u8; 16];
    let mut desc = [0u8; 48];
    let mut version = DrmVersion {
        name_len: name.len() as u64,
        name: name.as_mut_ptr() as u64,
        date_len: date.len() as u64,
        date: date.as_mut_ptr() as u64,
        desc_len: desc.len() as u64,
        desc: desc.as_mut_ptr() as u64,
        ..DrmVersion::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_VERSION,
        &mut version as *mut DrmVersion as u64,
    ) != 0
        || version.version_major < 1
        || !name.starts_with(b"kavrion")
    {
        fail(2);
    }
    write(b"drm: version ok\n");

    // GET_CAP DRM_CAP_DUMB_BUFFER.
    let mut cap = DrmGetCap {
        capability: DRM_CAP_DUMB_BUFFER,
        value: 0,
    };
    if sys_ioctl(fd, DRM_IOCTL_GET_CAP, &mut cap as *mut DrmGetCap as u64) != 0 || cap.value == 0 {
        fail(3);
    }

    // GETRESOURCES first for the counts, then for the id arrays.
    let mut counts = DrmModeCardRes::default();
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_GETRESOURCES,
        &mut counts as *mut DrmModeCardRes as u64,
    ) != 0
        || counts.count_crtcs != 1
        || counts.count_connectors != 1
        || counts.count_encoders != 1
    {
        fail(4);
    }
    let mut fbs = [0u32; 8];
    let mut crtcs = [0u32; 4];
    let mut connectors = [0u32; 4];
    let mut encoders = [0u32; 4];
    let mut resources = DrmModeCardRes {
        fb_id_ptr: fbs.as_mut_ptr() as u64,
        crtc_id_ptr: crtcs.as_mut_ptr() as u64,
        connector_id_ptr: connectors.as_mut_ptr() as u64,
        encoder_id_ptr: encoders.as_mut_ptr() as u64,
        count_fbs: fbs.len() as u32,
        count_crtcs: crtcs.len() as u32,
        count_connectors: connectors.len() as u32,
        count_encoders: encoders.len() as u32,
        ..DrmModeCardRes::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_GETRESOURCES,
        &mut resources as *mut DrmModeCardRes as u64,
    ) != 0
        || crtcs[0] != MOCK_CRTC_ID
        || connectors[0] != MOCK_CONNECTOR_ID
        || encoders[0] == 0
    {
        fail(4);
    }

    // GETCONNECTOR proves the mode list is reachable through the same ioctl.
    let mut connector_encoders = [0u32; 4];
    let mut modes = [DrmModeModeInfo::default(); 2];
    let mut connector = DrmModeGetConnector {
        encoders_ptr: connector_encoders.as_mut_ptr() as u64,
        modes_ptr: modes.as_mut_ptr() as u64,
        count_modes: modes.len() as u32,
        count_encoders: connector_encoders.len() as u32,
        connector_id: MOCK_CONNECTOR_ID,
        ..DrmModeGetConnector::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_GETCONNECTOR,
        &mut connector as *mut DrmModeGetConnector as u64,
    ) != 0
        || connector.connection != DRM_MODE_CONNECTED
        || connector.connector_type != DRM_MODE_CONNECTOR_VIRTUAL
        || connector.count_modes == 0
        || connector.count_encoders != 1
    {
        fail(4);
    }

    // CREATE_DUMB 256x128 XRGB8888.
    let mut dumb = DumbBuffer {
        height: 128,
        width: 256,
        bpp: 32,
        ..DumbBuffer::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_CREATE_DUMB,
        &mut dumb as *mut DumbBuffer as u64,
    ) != 0
        || dumb.handle == 0
        || dumb.pitch != 1024
        || dumb.size != 131_072
    {
        fail(5);
    }
    write(b"drm: dumb ok\n");

    // MAP_DUMB then mmap the frames MAP_SHARED with read/write.
    let mut map = DrmModeMapDumb {
        handle: dumb.handle,
        ..DrmModeMapDumb::default()
    };
    let map_result = sys_ioctl(
        fd,
        DRM_IOCTL_MODE_MAP_DUMB,
        &mut map as *mut DrmModeMapDumb as u64,
    );
    if map_result != 0 || map.offset == 0 {
        write(b"drm: map ioctl=");
        write_u64(map_result.unsigned_abs());
        write(b" offset=");
        write_u64(map.offset);
        write(b"\n");
        fail(6);
    }
    let address = sys_mmap(
        0,
        dumb.size,
        PROT_READ | PROT_WRITE,
        MAP_SHARED,
        fd as u64,
        map.offset,
    );
    if address <= 0 || (address as u64) & 0xfff != 0 {
        write(b"drm: mmap=");
        write_i64(address);
        write(b" offset=");
        write_u64(map.offset);
        write(b"\n");
        fail(6);
    }
    let words = (dumb.size as usize) / 4;
    let data = address as *mut u32;
    for index in 0..words {
        // SAFETY: `address` is a successful MAP_SHARED mapping of `dumb.size`
        // bytes and `index < words` stays inside it. The kernel installed
        // writable user PTEs over the dumb-buffer frames.
        unsafe {
            data.add(index).write_volatile(0x0011_2233 ^ index as u32);
        }
    }
    // SAFETY: as above; both indices are inside the mapping.
    let first = unsafe { data.read_volatile() };
    let last = unsafe { data.add(words - 1).read_volatile() };
    if first != 0x0011_2233 || last != (0x0011_2233 ^ (words as u32 - 1)) {
        write(b"drm: pattern first=");
        write_u64(first as u64);
        write(b" last=");
        write_u64(last as u64);
        write(b" expected=");
        write_u64((0x0011_2233 ^ (words as u32 - 1)) as u64);
        write(b"\n");
        fail(6);
    }
    write(b"drm: map ok\n");

    // ADDFB2 over the same handle/pitch/size.
    let mut fb = DrmModeFbCmd2 {
        width: 256,
        height: 128,
        pixel_format: DRM_FORMAT_XRGB8888,
        handles: [dumb.handle, 0, 0, 0],
        pitches: [dumb.pitch, 0, 0, 0],
        ..DrmModeFbCmd2::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_ADDFB2,
        &mut fb as *mut DrmModeFbCmd2 as u64,
    ) != 0
        || fb.fb_id == 0
    {
        fail(7);
    }

    // SETCRTC with the 256x128 mode and connector 1.
    let connector_ids = [MOCK_CONNECTOR_ID];
    let mut crtc = DrmModeCrtc {
        set_connectors_ptr: connector_ids.as_ptr() as u64,
        count_connectors: 1,
        crtc_id: MOCK_CRTC_ID,
        fb_id: fb.fb_id,
        mode_valid: 1,
        mode: mode_256x128(),
        ..DrmModeCrtc::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_SETCRTC,
        &mut crtc as *mut DrmModeCrtc as u64,
    ) != 0
    {
        fail(8);
    }

    // Synchronous PAGE_FLIP to the same framebuffer.
    let flip = DrmModeCrtcPageFlip {
        crtc_id: MOCK_CRTC_ID,
        fb_id: fb.fb_id,
        flags: 0,
        reserved: 0,
        user_data: 0,
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_PAGE_FLIP,
        &flip as *const DrmModeCrtcPageFlip as u64,
    ) != 0
    {
        fail(9);
    }
    write(b"drm: flip ok\n");

    // Teardown in the only order the backend accepts: disable scanout,
    // remove the framebuffer, unmap, destroy the dumb buffer, close.
    let disable = DrmModeCrtc {
        crtc_id: MOCK_CRTC_ID,
        ..DrmModeCrtc::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_SETCRTC,
        &disable as *const DrmModeCrtc as u64,
    ) != 0
        || sys_ioctl(fd, DRM_IOCTL_MODE_RMFB, &fb.fb_id as *const u32 as u64) != 0
        || sys_munmap(address as u64, dumb.size) != 0
        || sys_ioctl(
            fd,
            DRM_IOCTL_MODE_DESTROY_DUMB,
            &DrmModeDestroyDumb {
                handle: dumb.handle,
            } as *const DrmModeDestroyDumb as u64,
        ) != 0
    {
        fail(10);
    }
    let _ = sys_close(fd);
    write(b"drm: ok\n");
    sys_exit(0)
}

fn mode_256x128() -> DrmModeModeInfo {
    let mut mode = DrmModeModeInfo::default();
    mode.hdisplay = 256;
    mode.vdisplay = 128;
    mode.vrefresh = 60;
    mode.hsync_start = 280;
    mode.hsync_end = 392;
    mode.htotal = 416;
    mode.vsync_start = 131;
    mode.vsync_end = 134;
    mode.vtotal = 158;
    mode.clock = 416 * 158 * 60 / 1000;
    mode.name[..7].copy_from_slice(b"256x128");
    mode
}

fn fail(step: u64) -> ! {
    write(b"drm: fail step=");
    write_u64(step);
    write(b"\n");
    sys_exit(1)
}

fn write(bytes: &[u8]) {
    let _ = syscall3(SYS_WRITE, 1, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn write_i64(value: i64) {
    if value < 0 {
        write(b"-");
        write_u64(value.unsigned_abs());
    } else {
        write_u64(value as u64);
    }
}

fn write_u64(mut value: u64) {
    if value == 0 {
        write(b"0");
        return;
    }
    let mut digits = [0u8; 20];
    let mut len = 0;
    while value > 0 {
        digits[len] = b'0' + (value % 10) as u8;
        value /= 10;
        len += 1;
    }
    let mut out = [0u8; 20];
    for index in 0..len {
        out[index] = digits[len - 1 - index];
    }
    write(&out[..len]);
}

fn sys_openat(dirfd: i64, path: &[u8], flags: u64, mode: u64) -> i64 {
    syscall4(SYS_OPENAT, dirfd as u64, path.as_ptr() as u64, flags, mode) as i64
}

fn sys_close(fd: i64) -> i64 {
    syscall3(SYS_CLOSE, fd as u64, 0, 0) as i64
}

fn sys_ioctl(fd: i64, request: u64, arg: u64) -> i64 {
    syscall3(SYS_IOCTL, fd as u64, request, arg) as i64
}

#[allow(clippy::too_many_arguments)]
fn sys_mmap(address: u64, length: u64, protection: u64, flags: u64, fd: u64, offset: u64) -> i64 {
    syscall6(SYS_MMAP, address, length, protection, flags, fd, offset) as i64
}

fn sys_munmap(address: u64, length: u64) -> i64 {
    syscall3(SYS_MUNMAP, address, length, 0) as i64
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall3(SYS_EXIT, status, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

fn syscall3(number: u64, a1: u64, a2: u64, a3: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` enters the kernel with the Linux x86_64 ABI and
    // returns to the next instruction; rcx and r11 are clobbered.
    unsafe {
        core::arch::asm!(
            "syscall",
            inlateout("rax") number => result,
            in("rdi") a1,
            in("rsi") a2,
            in("rdx") a3,
            lateout("rcx") _,
            lateout("r11") _,
            options(nostack),
        );
    }
    result
}

fn syscall4(number: u64, a1: u64, a2: u64, a3: u64, a4: u64) -> u64 {
    let result: u64;
    // SAFETY: as in `syscall3`; the fourth argument goes in r10.
    unsafe {
        core::arch::asm!(
            "syscall",
            inlateout("rax") number => result,
            in("rdi") a1,
            in("rsi") a2,
            in("rdx") a3,
            in("r10") a4,
            lateout("rcx") _,
            lateout("r11") _,
            options(nostack),
        );
    }
    result
}

fn syscall6(number: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64, a6: u64) -> u64 {
    let result: u64;
    // SAFETY: as in `syscall3`; arguments 4-6 go in r10, r8 and r9.
    unsafe {
        core::arch::asm!(
            "syscall",
            inlateout("rax") number => result,
            in("rdi") a1,
            in("rsi") a2,
            in("rdx") a3,
            in("r10") a4,
            in("r8") a5,
            in("r9") a6,
            lateout("rcx") _,
            lateout("r11") _,
            options(nostack),
        );
    }
    result
}
