// The stock loader keeps a sequential cursor but has no seek. Keep skips bounded.
extern "C" fn io(id: i32, op: i32, mut off: usize, p: *mut u8, n: usize) -> i32 {
    if id!=0 || op!=0 || p.is_null() || n>16384 {return -5}
    let a=api();
    let start=a.now();
    let mut data=unsafe{slice::from_raw_parts_mut(p,n)};
    while !data.is_empty() {
        let i=(off>>17) as u8;
        let name=[b'd', b'0'+i/10,b'0'+i%10];
        let pos=off&131071;
        let len=data.len().min(131072-pos);
        let file=unsafe{core::str::from_utf8_unchecked(&name)};
        if a.file_read(file,pos,&mut data[..len])!=len as i32 {return -5}
        off+=len;
        data=&mut data[len..];
    }
    count(0,1);
    count(1,a.now().wrapping_sub(start));
    n as i32
}

#[no_mangle]
pub static mut WP:usize=0;
#[no_mangle]
pub static mut TABLE_SPEC:[u32;12]=[0xa9721845;12];

// Each pair is a stable pack ID and this build's Thumb function offset.
#[no_mangle]
pub static mut CALLBACKS: [[u32; 2]; 79] = [[0xfeed1247; 2]; 79];

fn callback(id: usize) -> Option<usize> {
    let pairs = addr_of_mut!(CALLBACKS).cast::<[u32; 2]>();
    for index in 0..79 {
        let [token, offset] = unsafe { pairs.add(index).read_volatile() };
        if token as usize == id {
            return Some(offset as usize);
        }
    }
    None
}

fn tables<'a>(a:&Api,ram:&'a mut [u8])->Option<&'a mut [u8]> {
    extern "C" {
        static APP_BASE:u8;
        fn verify_table(src:*const u8,n:usize,hash:*const u32)->i32;
        fn tinf_uncompress(out:*mut u8,n:*mut usize,src:*const u8,size:usize)->i32;
    }
    unsafe {
        let spec=addr_of_mut!(TABLE_SPEC).read_volatile();
        let [space,packed,init,nrel,..]=spec;
        let (work,pool)=ram.split_at_mut(space as usize);
        work.fill(0);
        let input=&mut pool[..packed as usize];
        if a.file_read("v4tbl",0,input)!=packed as i32 ||
           verify_table(input.as_ptr(),input.len(),spec.as_ptr().add(4))!=1 {return None}
        let mut n=init as usize;
        if tinf_uncompress(work.as_mut_ptr(),&mut n,input.as_ptr(),input.len())!=0 || n!=init as usize {return None}
        let base=work.as_mut_ptr() as usize;
        let image=core::ptr::addr_of!(APP_BASE) as usize;
        for i in 0..nrel as usize {
            let at=work.as_ptr().add(n-4*i-4).cast::<u32>().read() as usize;
            let ptr=work.as_mut_ptr().add(at).cast::<usize>();
            let x=ptr.read();
            ptr.write(if x>=0x100000 {base+x-0x100000} else {image+callback(x)?});
        }
        work[n-nrel as usize*4..n].fill(0);
        addr_of_mut!(WP).write_volatile(base);
        Some(pool)
    }
}

