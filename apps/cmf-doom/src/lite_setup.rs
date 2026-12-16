// The 40 archive chunks and the tables are fixed at build time. Accept only
// those bytes, in this app's own file namespace. Completed files can be reused.
const BANK:usize=131072;
#[no_mangle]
pub static mut BANK_HASH:[[u32;8];40]=[[0xceb15ece;8];40];
extern "C" {fn verify_table(src:*const u8,n:usize,hash:*const u32)->i32;}
fn valid(bytes:&[u8],hash:*const u32)->bool {
    unsafe{verify_table(bytes.as_ptr(),bytes.len(),hash)==1}
}
fn screen(a:&Api,label:&str,done:u16){
    a.rect(0,0,466,466,0);
    a.text(155,154,"DOOM LITE",0xffff);
    a.text(95,212,label,0xffff);
    a.rect(110,280,246,8,0x3186);
    if done>0 {a.rect(110,280,done*6,8,0xfd20);}
    a.show();
}
fn setup(a:&Api,buf:&mut [u8],tag:&[u8])->i32 {
    screen(a,"Send data from PC",0);
    let mut msg=[0u8;128];
    let mut complete=0u8;
    loop {
        if let Some(e)=a.event(100) {
            if e.kind==BUTTON {return 0}
        }
        while let Some(m)=a.recv(&mut msg) {
            if m==b"DWP?" {a.send(tag); continue}
            if m.len()<3 || m[0]!=0xda {continue}
            let id=m[2];
            if id==41 && complete==41 && m[1]==3 {
                if a.file_write("ready",tag,false)!=tag.len() as i32 {return -5}
                screen(a,"Ready. Reopen app",41);
                a.send(b"DONE");
                a.keep_screen_on(false);
                loop {if let Some(e)=a.event(500) {if e.kind==BUTTON || e.kind==TOUCH_DOWN {return 0}}}
            }
            if id>40 || id>complete {continue}
            let b=[b'd',b'0'+id/10,b'0'+id%10];
            let name=if id==40 {"tables"} else {unsafe{core::str::from_utf8_unchecked(&b)}};
            let (size,hash)=unsafe{
                if id==40 {
                    let p=addr_of_mut!(TABLE_SPEC).cast::<u32>();
                    (p.add(1).read_volatile() as usize,p.add(4))
                } else {
                    (if id==39 {LAST_BANK} else {BANK},addr_of_mut!(BANK_HASH).cast::<u32>().add(id as usize*8))
                }
            };
            let data=&mut buf[..size];
            let status=match m[1] {
                0 => {
                    if a.file_read(name,0,data)==size as i32 && valid(data,hash) {1}
                    else {data.fill(0);0}
                }
                1 if m.len()>5 => {
                    let pos=u16::from_le_bytes([m[3],m[4]]) as usize*120;
                    if let Some(dst)=data.get_mut(pos..pos+m.len()-5) {dst.copy_from_slice(&m[5..]);}
                    continue
                }
                2 if valid(data,hash) => {
                    let mut ok=true;
                    for (i,c) in data.chunks(cmf_wp2_app::FILE_CHUNK).enumerate() {
                        if a.file_write(name,c,i>0)!=c.len() as i32 {ok=false;break}
                    }
                    if ok && a.file_read(name,0,data)==size as i32 && valid(data,hash) {1} else {2}
                }
                _=>0,
            };
            if status==1 && id==complete {
                complete+=1;
                screen(a,"Checking game data",complete as u16);
            }
            a.send(&[0xda,m[1],id,status]);
        }
    }
}

