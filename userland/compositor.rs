//! F4.3 compositor presentation: opens `card0`, creates a 640x400 XRGB8888
//! dumb buffer, composes terminal/editor/monitor with `kernel-gfx`, copies via
//! `pitch / 4`, presents with `ADDFB2`/`SETCRTC`/`PAGE_FLIP` and verifies
//! mapped pixels. Markers: `compositor: drm ok`, `render ok`, `flip ok`, `ok`.
//! The 16 MiB NOBITS arena lives in the high user window (low ELF is 4 MiB)
//! and is mapped with `MAP_FIXED|MAP_ANONYMOUS` before the first allocation.

#![no_std]
#![no_main]

use core::alloc::{GlobalAlloc, Layout};
use core::panic::PanicInfo;
use core::ptr;
use core::sync::atomic::{AtomicUsize, Ordering};

use kernel_gfx::compositor::{Compositor, Editor, Monitor, Terminal, Window};
use kernel_gfx::drm::{
    DRM_CAP_DUMB_BUFFER, DRM_FORMAT_XRGB8888, DRM_IOCTL_GET_CAP, DRM_IOCTL_MODE_ADDFB2,
    DRM_IOCTL_MODE_CREATE_DUMB, DRM_IOCTL_MODE_DESTROY_DUMB, DRM_IOCTL_MODE_GETRESOURCES,
    DRM_IOCTL_MODE_MAP_DUMB, DRM_IOCTL_MODE_PAGE_FLIP, DRM_IOCTL_MODE_RMFB, DRM_IOCTL_MODE_SETCRTC,
    DrmGetCap, DrmModeCardRes, DrmModeCrtc, DrmModeCrtcPageFlip, DrmModeDestroyDumb, DrmModeFbCmd2,
    DrmModeMapDumb, DrmModeModeInfo, DumbBuffer,
};
use kernel_gfx::{GLYPH_HEIGHT, GLYPH_WIDTH, Rect};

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
const MAP_PRIVATE: u64 = 0x02;
const MAP_FIXED: u64 = 0x10;
const MAP_ANONYMOUS: u64 = 0x20;

const WIDTH: u32 = 640;
const HEIGHT: u32 = 400;
const ARENA_SIZE: usize = 16 * 1024 * 1024;

const SCREEN_BACKGROUND: u32 = 0x0008_0c14;
const TERMINAL_FOREGROUND: u32 = 0x00e0_e8f0;
const TERMINAL_BACKGROUND: u32 = 0x0010_1018;
const TERMINAL_CURSOR: u32 = 0x0040_c080;
const EDITOR_FOREGROUND: u32 = 0x00d0_d8e8;
const EDITOR_BACKGROUND: u32 = 0x0014_1820;
const EDITOR_CURSOR: u32 = 0x00e0_a040;
const MONITOR_FOREGROUND: u32 = 0x00a0_e0ff;
const MONITOR_BACKGROUND: u32 = 0x000c_1018;
const TERMINAL_ID: u32 = 1;
const EDITOR_ID: u32 = 2;
const MONITOR_ID: u32 = 3;

// Linker-provided bounds of the static `.arena` NOBITS section.
unsafe extern "C" {
    static _arena_start: u8;
    static _arena_end: u8;
}
/// 16 MiB bump arena with interior mutability and no destructor.
#[repr(align(64))]
struct BumpArena(core::cell::UnsafeCell<[u8; ARENA_SIZE]>);
// SAFETY: only `alloc` mutates it, handing out disjoint aligned slices.
unsafe impl Sync for BumpArena {}

#[unsafe(link_section = ".arena")]
static ARENA: BumpArena = BumpArena(core::cell::UnsafeCell::new([0; ARENA_SIZE]));
static ARENA_NEXT: AtomicUsize = AtomicUsize::new(0);

struct BumpAllocator;

// SAFETY: `alloc` returns null on exhaustion and never shares a byte range.
unsafe impl GlobalAlloc for BumpAllocator {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let base = arena_base();
        let align = layout.align().max(1);
        if !base.is_multiple_of(align) {
            return ptr::null_mut();
        }
        let mut offset = ARENA_NEXT.load(Ordering::Relaxed);
        loop {
            let Some(aligned) = offset
                .checked_add(align - 1)
                .map(|value| value & !(align - 1))
            else {
                return ptr::null_mut();
            };
            let Some(end) = aligned.checked_add(layout.size()) else {
                return ptr::null_mut();
            };
            if end > ARENA_SIZE {
                return ptr::null_mut();
            }
            // SAFETY: the CAS publishes a range only after every bound check;
            // the winner owns `[aligned, end)`.
            match ARENA_NEXT.compare_exchange_weak(
                offset,
                end,
                Ordering::Relaxed,
                Ordering::Relaxed,
            ) {
                Ok(_) => return (base + aligned) as *mut u8,
                Err(actual) => offset = actual,
            }
        }
    }

    unsafe fn dealloc(&self, _ptr: *mut u8, _layout: Layout) {}
}

#[global_allocator]
static ALLOCATOR: BumpAllocator = BumpAllocator;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail(0)
}

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    match run() {
        Ok(()) => sys_exit(0),
        Err(step) => fail(step),
    }
}

fn run() -> Result<(), u64> {
    map_arena()?;
    let fd = sys_openat(AT_FDCWD, b"/dev/dri/card0\0", O_RDWR, 0);
    if fd < 0 {
        return Err(1);
    }
    let mut cap = DrmGetCap {
        capability: DRM_CAP_DUMB_BUFFER,
        value: 0,
    };
    if sys_ioctl(fd, DRM_IOCTL_GET_CAP, &mut cap as *mut DrmGetCap as u64) != 0 || cap.value == 0 {
        return Err(2);
    }
    // Two-call GETRESOURCES: counts first, then the single CRTC/connector id.
    let mut counts = DrmModeCardRes::default();
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_GETRESOURCES,
        &mut counts as *mut DrmModeCardRes as u64,
    ) != 0
        || counts.count_crtcs != 1
        || counts.count_connectors != 1
    {
        return Err(3);
    }
    let mut fbs = [0u32; 1];
    let mut crtcs = [0u32; 1];
    let mut connectors = [0u32; 1];
    let mut encoders = [0u32; 1];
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
        || crtcs[0] == 0
        || connectors[0] == 0
    {
        return Err(3);
    }
    let crtc_id = crtcs[0];
    let connector_id = connectors[0];
    // 640x400 XRGB8888; the kernel returns the 64-byte-aligned pitch.
    let mut dumb = DumbBuffer::new(WIDTH, HEIGHT, 32);
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_CREATE_DUMB,
        &mut dumb as *mut DumbBuffer as u64,
    ) != 0
        || dumb.handle == 0
        || dumb.pitch != WIDTH * 4
        || dumb.size != u64::from(dumb.pitch) * u64::from(HEIGHT)
    {
        return Err(4);
    }
    let mut map_request = DrmModeMapDumb {
        handle: dumb.handle,
        ..DrmModeMapDumb::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_MAP_DUMB,
        &mut map_request as *mut DrmModeMapDumb as u64,
    ) != 0
    {
        return Err(5);
    }
    let mapped = sys_mmap(
        0,
        dumb.size,
        PROT_READ | PROT_WRITE,
        MAP_SHARED,
        fd as u64,
        map_request.offset,
    );
    if mapped <= 0 || (mapped as u64) & 0xfff != 0 {
        return Err(5);
    }
    let mut fb = DrmModeFbCmd2 {
        width: WIDTH,
        height: HEIGHT,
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
        return Err(6);
    }
    let connector_ids = [connector_id];
    let mode = DrmModeModeInfo::new(WIDTH, HEIGHT, 60);
    let mut crtc = DrmModeCrtc {
        set_connectors_ptr: connector_ids.as_ptr() as u64,
        count_connectors: connector_ids.len() as u32,
        crtc_id,
        fb_id: fb.fb_id,
        mode_valid: 1,
        mode,
        ..DrmModeCrtc::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_SETCRTC,
        &mut crtc as *mut DrmModeCrtc as u64,
    ) != 0
    {
        return Err(7);
    }
    write(b"compositor: drm ok\n");
    // Deterministic scene: terminal, editor and monitor.
    let mut compositor = Compositor::with_background(WIDTH, HEIGHT, SCREEN_BACKGROUND);
    let mut terminal_window =
        Window::with_title(TERMINAL_ID, Rect::new(12, 12, 360, 210), "terminal");
    let mut terminal = Terminal::with_prompt(
        terminal_window.surface.width() / GLYPH_WIDTH,
        terminal_window.surface.height() / GLYPH_HEIGHT,
        "$ ",
    );
    terminal.feed_str("kavrion compositor\nhello from userland\n");
    if terminal.render(
        &mut terminal_window.surface,
        TERMINAL_FOREGROUND,
        TERMINAL_BACKGROUND,
        TERMINAL_CURSOR,
    ) == 0
    {
        return Err(8);
    }
    compositor.add_window(terminal_window);
    let mut editor_window = Window::with_title(EDITOR_ID, Rect::new(384, 12, 244, 210), "editor");
    let mut editor = Editor::new();
    editor.insert_str("fn main() {\n    render();\n}\n");
    if editor.render(
        &mut editor_window.surface,
        EDITOR_FOREGROUND,
        EDITOR_BACKGROUND,
        EDITOR_CURSOR,
    ) == 0
    {
        return Err(8);
    }
    compositor.add_window(editor_window);
    let mut monitor_window =
        Window::with_title(MONITOR_ID, Rect::new(24, 250, 300, 130), "monitor");
    let mut monitor = Monitor::with_capacity(5);
    monitor.set_line(0, "compositor 640x400");
    monitor.set_line(1, "drm dumb buffer");
    monitor.set_line(2, "windows 3");
    monitor.set_line(3, "page flip ready");
    if monitor.render(
        &mut monitor_window.surface,
        MONITOR_FOREGROUND,
        MONITOR_BACKGROUND,
    ) == 0
    {
        return Err(8);
    }
    compositor.add_window(monitor_window);
    if !compositor.focus_window(TERMINAL_ID) {
        return Err(8);
    }
    if compositor.render().is_empty() || compositor.windows().len() != 3 {
        return Err(8);
    }
    let stride_pixels = dumb.pitch as usize / 4;
    let words = dumb.size as usize / 4;
    // SAFETY: `mapped` is a successful MAP_SHARED mapping of `dumb.size`
    // bytes; `words` covers exactly that range, and the device frame memory
    // is writable through the mapping.
    let destination = unsafe { core::slice::from_raw_parts_mut(mapped as *mut u32, words) };
    if !compositor.copy_screen_to(destination, stride_pixels) {
        return Err(9);
    }
    if verify_mapping(destination, stride_pixels, &compositor).is_err() {
        return Err(9);
    }
    write(b"compositor: render ok\n");
    let flip = DrmModeCrtcPageFlip {
        crtc_id,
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
        return Err(10);
    }
    write(b"compositor: flip ok\n");
    // Backend order: disable scanout, RMFB, munmap, DESTROY_DUMB, close.
    let disable = DrmModeCrtc {
        crtc_id,
        ..DrmModeCrtc::default()
    };
    if sys_ioctl(
        fd,
        DRM_IOCTL_MODE_SETCRTC,
        &disable as *const DrmModeCrtc as u64,
    ) != 0
        || sys_ioctl(fd, DRM_IOCTL_MODE_RMFB, &fb.fb_id as *const u32 as u64) != 0
        || sys_munmap(mapped as u64, dumb.size) != 0
        || sys_ioctl(
            fd,
            DRM_IOCTL_MODE_DESTROY_DUMB,
            &DrmModeDestroyDumb {
                handle: dumb.handle,
            } as *const DrmModeDestroyDumb as u64,
        ) != 0
    {
        return Err(11);
    }
    let _ = sys_close(fd);
    write(b"compositor: ok\n");
    Ok(())
}
/// Maps the static high-window arena before the first heap allocation.
fn map_arena() -> Result<(), u64> {
    let start = arena_base();
    let end = arena_end();
    if start % 4096 != 0 || end.saturating_sub(start) != ARENA_SIZE {
        return Err(12);
    }
    if address_of_arena() != start {
        return Err(12);
    }
    let mapped = sys_mmap(
        start as u64,
        ARENA_SIZE as u64,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED,
        0,
        0,
    );
    if mapped != start as i64 {
        return Err(12);
    }
    Ok(())
}
fn arena_base() -> usize {
    // The linker defines `_arena_start`; taking its address does not
    // dereference it.
    ptr::addr_of!(_arena_start) as usize
}

fn arena_end() -> usize {
    // The linker defines `_arena_end`; taking its address does not
    // dereference it.
    ptr::addr_of!(_arena_end) as usize
}

fn address_of_arena() -> usize {
    ARENA.0.get() as usize
}
fn verify_mapping(data: &[u32], stride: usize, compositor: &Compositor) -> Result<(), ()> {
    if stride < WIDTH as usize || data.len() < stride.saturating_mul(HEIGHT as usize) {
        return Err(());
    }

    // The copy is exact across the visible width.
    for y in 0..HEIGHT {
        for x in 0..WIDTH {
            let expected = compositor.screen().pixel(x, y).ok_or(())?;
            if read_pixel(data, stride, x, y) != expected {
                return Err(());
            }
        }
    }

    if read_pixel(data, stride, 0, 0) != SCREEN_BACKGROUND {
        return Err(());
    }

    let terminal = compositor.window(TERMINAL_ID).ok_or(())?;
    let focused = compositor.focused() == Some(TERMINAL_ID);
    if terminal.rect.w == 0 || terminal.rect.h == 0 {
        return Err(());
    }
    let border = terminal.style.border_for(focused);
    let border_x = u32::try_from(terminal.rect.x).map_err(|_| ())?;
    let border_y = u32::try_from(terminal.rect.y).map_err(|_| ())?;
    if border == SCREEN_BACKGROUND || read_pixel(data, stride, border_x, border_y) != border {
        return Err(());
    }

    let inner = terminal.inner_rect();
    let title_area = Rect::new(inner.x, inner.y, inner.w, terminal.style.title_height);
    let title_pixels = count_color(
        data,
        stride,
        title_area,
        terminal.style.title_foreground_for(focused),
    );
    if title_pixels == 0 {
        return Err(());
    }

    if count_color(data, stride, terminal.client_rect(), TERMINAL_FOREGROUND) == 0 {
        return Err(());
    }
    let editor = compositor.window(EDITOR_ID).ok_or(())?;
    if count_color(data, stride, editor.client_rect(), EDITOR_FOREGROUND) == 0 {
        return Err(());
    }
    let monitor = compositor.window(MONITOR_ID).ok_or(())?;
    if count_color(data, stride, monitor.client_rect(), MONITOR_FOREGROUND) == 0 {
        return Err(());
    }
    Ok(())
}

fn read_pixel(data: &[u32], stride: usize, x: u32, y: u32) -> u32 {
    data[(y as usize) * stride + x as usize]
}

fn count_color(data: &[u32], stride: usize, rect: Rect, color: u32) -> u32 {
    let mut count = 0;
    let top = i64::from(rect.y.max(0));
    let bottom = rect.bottom().clamp(0, i64::from(HEIGHT));
    let left = i64::from(rect.x.max(0));
    let right = rect.right().clamp(0, i64::from(WIDTH));
    for y in top..bottom {
        for x in left..right {
            if read_pixel(data, stride, x as u32, y as u32) == color {
                count += 1;
            }
        }
    }
    count
}

fn fail(step: u64) -> ! {
    write(b"compositor: fail step=");
    write_u64(step);
    write(b"\n");
    sys_exit(1)
}

fn write(bytes: &[u8]) {
    let _ = syscall3(SYS_WRITE, 1, bytes.as_ptr() as u64, bytes.len() as u64);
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

fn sys_ioctl(fd: i64, request: u32, arg: u64) -> i64 {
    syscall3(SYS_IOCTL, fd as u64, u64::from(request), arg) as i64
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

#[allow(clippy::too_many_arguments)]
fn syscall6(number: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64, a6: u64) -> u64 {
    let result: u64;
    // SAFETY: as in `syscall3`; r10, r8 and r9 carry arguments 4..6.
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
