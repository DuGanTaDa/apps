#![no_std]
#![no_main]
use cmf_wp2_app::{
    memory::Memory, Api, BUTTON, CROWN, FILE_CHUNK, PAUSE, RESUME, TOUCH_DOWN, TOUCH_UP,
};
use core::{ptr::addr_of_mut, slice};
cmf_wp2_app::entry!(run);
type Io = extern "C" fn(i32, i32, usize, *mut u8, usize) -> i32;
extern "C" {
    fn boot(
        mem: *mut u8,
        len: usize,
        io: Io,
        exit: extern "C" fn(i32),
        log: extern "C" fn(*const u8),
    ) -> i32;
    fn pixels() -> *const u8;
    fn palette() -> *const u8;
    fn key(k: i32, down: i32);
    fn tick();
    fn query(i: i32) -> i32;
    fn mix16(out: *mut i16, n: i32);
}
fn api() -> &'static Api {
    cmf_wp2_app::api().unwrap()
}
extern "C" fn exit(code: i32) {
    (api().exit)(code)
}
extern "C" fn log(_: *const u8) {}
// Synchronous UI reads into the owned arena. The record lives inside the app image.
static mut READ: [u32; 4] = [0; 4];
#[no_mangle]
pub static mut TIMINGS: [u32; 11] = [0; 11];
fn count(i: usize, v: u32) {
    unsafe {
        let t = addr_of_mut!(TIMINGS).cast::<u32>().add(i);
        t.write_volatile(t.read_volatile().wrapping_add(v));
    }
}
const FILES: [&str; 8] = [
    "doom.dwp", "config", "save0", "save1", "save2", "save3", "save4", "save5",
];
// The C engine uses sequential writes. Separate save and cfg files never alias the archive.
extern "C" fn io(id: i32, op: i32, off: usize, p: *mut u8, n: usize) -> i32 {
    let Some(&name) = FILES.get(id as usize) else {
        return -22;
    };
    let a = api();
    if op == 1 && id != 0 {
        let mut buf = [0u8; 2048];
        let mut size = 0;
        while size <= 262144 {
            let k = a.file_read(name, size, &mut buf);
            if k < 0 {
                return k;
            }
            size += k as usize;
            if id >= 2 {
                refill();
            }
            if k < buf.len() as i32 {
                return size as i32;
            }
        }
        return -22;
    }
    if p.is_null() || n > 262144 {
        return -22;
    }
    if op == 0 && id == 0 && n > 0 && n <= 16384 {
        let start = a.now();
        let rec = addr_of_mut!(READ);
        unsafe {
            rec.write([0x0c1e, off as u32, p as u32, n as u32]);
        }
        let result = (a.lv_submit)(rec.cast(), 16);
        count(0, 1);
        count(1, a.now().wrapping_sub(start));
        return result;
    }
    if op == 0 {
        let mut done = 0usize;
        for chunk in unsafe { slice::from_raw_parts_mut(p, n) }.chunks_mut(2048) {
            let k = a.file_read(name, off + done, chunk);
            if k < 0 {
                return k;
            }
            if id >= 2 {
                refill();
            }
            done += k as usize;
            if (k as usize) < chunk.len() {
                break;
            }
        }
        return done as i32;
    }
    if op != 2 || id == 0 {
        return -22;
    }
    let mut append = off > 0;
    for chunk in unsafe { slice::from_raw_parts(p, n) }.chunks(FILE_CHUNK) {
        if a.file_write(name, chunk, append) != chunk.len() as i32 {
            return -5;
        }
        if id >= 2 {
            refill();
        }
        append = true;
    }
    n as i32
}
fn draw(frame: &mut [u16]) {
    extern "C" {
        fn panel(frame: *mut u16, idx: *const u8, pal: *const u8);
    }
    assert_eq!(frame.len(), 466 * 466);
    unsafe { panel(frame.as_mut_ptr(), pixels(), palette()) }
}
fn press(k: i32, down: bool) {
    if k != 0 {
        unsafe { key(k, down as i32) }
    }
}
fn button(x: i16, y: i16, menu: bool) -> i32 {
    if menu && y < 80 {
        return 27;
    }
    if unsafe { query(10) != 0 } {
        return if x < 200 { 110 } else { 121 };
    }
    if unsafe { query(11) != 0 } {
        return if x < 140 {
            127
        } else if unsafe { query(12) == 0 } {
            97
        } else {
            13
        };
    }
    if menu {
        return if y < 170 {
            173
        } else if y > 300 {
            175
        } else if x < 110 {
            27
        } else {
            13
        };
    }
    // Use the whole rim as a four-way pad. Auxiliary controls are confined
    // to the four inner diagonals. A held contact keeps its original action.
    if unsafe { query(6) == 0 } {
        return 27;
    }
    let dx = i32::from(x) - 233;
    let dy = i32::from(y) - 233;
    let (ax, ay) = (dx.abs(), dy.abs());
    if ax <= 55 && ay <= 55 {
        return 157;
    }
    if (56..=116).contains(&ax) && (56..=116).contains(&ay) {
        return match (dx < 0, dy < 0) {
            (true, true) => 27,                    // menu
            (false, true) => unsafe { query(13) }, // cycle
            (true, false) => 9,                    // map
            (false, false) => 32,                  // use
        };
    }
    if ax > ay {
        if dx < 0 {
            44
        } else {
            46
        }
    } else if dy < 0 {
        173
    } else {
        175
    }
}
static mut PCM: [i16; 512] = [0; 512];
// All calls run on the single game thread. During level changes the C
// reader also invokes this after a completed I/O, once S_Start has returned.
// No Rust slice lives across a mixer call. The guard protects first-use I/O.
static mut AUDIO: bool = false;
static mut SENT: usize = 1024;
static mut MIXING: bool = false;
#[no_mangle]
pub extern "C" fn refill() {
    let a = api();
    unsafe {
        if !AUDIO || MIXING {
            return;
        }
        MIXING = true;
        let mark = a.now();
        let p = addr_of_mut!(PCM).cast::<i16>();
        if SENT == 1024 && a.audio_queued() < 3072 {
            let before = a.now();
            mix16(p, 512);
            count(2, 1);
            count(3, a.now().wrapping_sub(before));
            SENT = 0;
        }
        if SENT < 1024 {
            let bytes = slice::from_raw_parts(p.cast::<u8>(), 1024);
            let n = a.audio_write(&bytes[SENT..]);
            if n < 0 {
                AUDIO = false;
                a.audio_close();
            } else {
                SENT += n as usize;
            }
        }
        count(8, a.now().wrapping_sub(mark));
        MIXING = false;
    }
}
fn run(a: &'static Api) -> i32 {
    if a.width != 466 || a.height != 466 {
        return -19;
    }
    let Ok(mem) = Memory::open(a) else { return -19 };
    let Ok(mut display) = a.display() else {
        return -19;
    };
    let Ok(mut arena) = mem.take(3014656..=3670016) else {
        return -12;
    };
    let ram = arena.as_mut_slice();
    // The SDK maps both the crown and a right swipe to BUTTON. Claiming
    // back prevents the loader from force-closing the app after a swipe.
    a.own_back(true);
    let boot_start = a.now();
    let rc = unsafe { boot(ram.as_mut_ptr(), ram.len(), io, exit, log) };
    count(9, a.now().wrapping_sub(boot_start));
    if rc != 0 {
        return rc;
    }
    a.keep_screen_on(true);
    unsafe {
        AUDIO = a.audio_open(16) == 0;
    }
    let (mut held, mut turn, mut remaining) = (0, 0, 0);
    // Key-up cannot cancel a touch before DOOM has sampled it.
    let (mut key_pending, mut release_pending) = (false, false);
    let mut paused = false;
    let mut due = a.now();
    let mut frac = 0;
    loop {
        let wait = if paused {
            100
        } else if (due.wrapping_sub(a.now()) as i32) > 5 {
            1
        } else {
            0
        };
        if let Some(e) = a.event(wait) {
            match e.kind {
                BUTTON if e.x == 1 => {
                    count(10, 1);
                    // A right drag may consume the release on some screens.
                    press(held, false);
                    held = 0;
                    key_pending = false;
                    release_pending = false;
                }
                BUTTON => break,
                PAUSE => {
                    press(held, false);
                    press(turn, false);
                    held = 0;
                    key_pending = false;
                    release_pending = false;
                    turn = 0;
                    remaining = 0;
                    paused = true;
                    unsafe {
                        SENT = 1024;
                    }
                }
                RESUME => {
                    paused = false;
                    due = a.now();
                }
                TOUCH_DOWN if !paused && (held == 0 || release_pending) => {
                    press(held, false);
                    held = button(e.x, e.y, unsafe { query(3) != 0 });
                    if held == 97 && unsafe { query(11) != 0 } {
                        press(97, true);
                        press(97, false);
                        held = 13;
                    }
                    press(held, true);
                    key_pending = true;
                    release_pending = false;
                }
                TOUCH_UP => {
                    if key_pending {
                        release_pending = true;
                    } else {
                        press(held, false);
                        held = 0;
                    }
                }
                CROWN if !paused => {
                    press(turn, false);
                    turn = if unsafe { query(3) != 0 } {
                        if e.delta > 0 {
                            175
                        } else {
                            173
                        }
                    } else if e.delta > 0 {
                        174
                    } else {
                        172
                    };
                    press(turn, true);
                    remaining = 3;
                }
                _ => {}
            }
        }
        if paused {
            continue;
        }
        refill();
        let now = a.now();
        if (now.wrapping_sub(due) as i32) < 0 {
            continue;
        }
        if now.wrapping_sub(due) > 150 {
            due = now
        }
        frac += 1000;
        due = due.wrapping_add(frac / 35);
        frac %= 35;
        let mark = a.now();
        unsafe { tick() }
        count(4, 1);
        count(5, a.now().wrapping_sub(mark));
        key_pending = false;
        if release_pending {
            press(held, false);
            held = 0;
            release_pending = false;
        }
        if remaining > 0 {
            remaining -= 1;
            if remaining == 0 {
                press(turn, false);
                turn = 0;
            }
        }
        if let Ok(Some(mut f)) = display.try_acquire() {
            let mark = a.now();
            draw(f.pixels());
            count(6, 1);
            count(7, a.now().wrapping_sub(mark));
            let _ = f.present();
        }
    }
    if unsafe { AUDIO } {
        a.audio_close();
    }
    a.keep_screen_on(false);
    0
}
