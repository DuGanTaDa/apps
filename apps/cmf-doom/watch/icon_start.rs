// The menu reads the icon from storage. On launch its RAM can hold the
// beginning of the game again. This routine and tinflate live beyond that area.
#[no_mangle]
#[link_section = ".icon_start"]
pub unsafe extern "C" fn icon_start(api: &'static Api) -> i32 {
    extern "C" {
        static mut APP_BASE: u8;
        static ICON_META: [u32; 512];
        fn tinf_uncompress(out: *mut u8, size: *mut usize, src: *const u8, len: usize) -> i32;
        fn _start(api: &'static Api) -> i32;
    }
    let base = core::ptr::addr_of_mut!(APP_BASE);
    let meta = core::ptr::addr_of!(ICON_META).cast::<u32>();
    let start = meta.read() as usize;
    let compressed = meta.add(1).read() as usize;
    let expected = meta.add(2).read() as usize;
    let count = meta.add(3).read() as usize;
    let mut length = expected;
    if tinf_uncompress(base, &mut length, base.add(start), compressed) != 0 || length != expected {
        return -5;
    }
    // The SDK already relocated these literals in the uncompressed tail.
    for index in 0..count {
        let pair = meta.add(4 + 2 * index);
        let destination = pair.read() as usize;
        base.add(destination).cast::<u32>().write(pair.add(1).read());
    }
    core::arch::asm!("dsb sy", "isb sy", options(nostack));
    _start(api)
}

