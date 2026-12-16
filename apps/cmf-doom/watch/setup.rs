// QR version 3-M for https://dugantada.github.io/CMF-Arcade/.
// The low bit of each row is the leftmost module.
const INSTALLER_QR: [u32; 29] = [
    0x1fc1ed7f, 0x10592441, 0x17479a5d, 0x174def5d, 0x1745e55d,
    0x105f3941, 0x1fd5557f, 0x00134700, 0x13ee49d1, 0x1fc7d0b3,
    0x1015e358, 0x1aa356b1, 0x08337b58, 0x1fe7d120, 0x1752f4c6,
    0x187fae2e, 0x083a2ce8, 0x1bc77927, 0x146499f0, 0x185ec828,
    0x13f6ebef, 0x111e9d00, 0x175de37f, 0x01163c41, 0x0bf8375d,
    0x10b5765d, 0x1e20925d, 0x1ad6f641, 0x0b90d97f,
];

// The firmware draws each ASCII character in a 16-pixel cell.
fn centered(a: &Api, y: i16, text: &str, color: u16) {
    a.text(233 - 8 * text.len() as i16, y, text, color);
}

fn installer(a: &Api) {
    a.rect(0, 0, 466, 466, 0x0841);
    centered(a, 48, "CMF Doom", 0xfd20);
    centered(a, 78, "Scan to install", 0xffff);
    // Seven pixels per module with a four-module white margin.
    a.rect(104, 104, 259, 259, 0xffff);
    for (y, &row) in INSTALLER_QR.iter().enumerate() {
        for x in 0..29 {
            if row & (1 << x) != 0 {
                a.rect(132 + x * 7, 132 + y as i16 * 7, 7, 7, 0);
            }
        }
    }
    centered(a, 382, "Connect watch", 0xffff);
    centered(a, 410, "Install data", 0xfd20);
    a.show();
}

fn screen(a: &Api, label: &str, done: u16) {
    a.rect(0, 0, 466, 466, 0x0841);
    centered(a, 146, "CMF Doom", 0xfd20);
    centered(a, 217, label, 0xffff);
    a.rect(110, 280, 246, 8, 0x3186);
    if done > 0 {
        a.rect(110, 280, done * 6, 8, 0xfd20);
    }
    a.show();
}

fn setup(a:&Api,buf:&mut [u8],tag:&[u8])->i32 {
    installer(a);
    let mut msg=[0u8;128];
    let mut complete=0u8;
    let mut active=255u8;
    loop {
        if let Some(e)=a.event(100) {
            if e.kind==BUTTON {return 0}
        }
        while let Some(m)=a.recv(&mut msg) {
            if m==b"DWP4?" {
                complete=0;
                active=255;
                a.send(tag);
                continue
            }
            if m.len()<3 || m[0]!=0xda {continue}
            let id=m[2];
            if m==[0xda,3,41] && complete==41 {
                if a.file_write("v4ok",tag,false)!=32 {return -5}
                screen(a,"Ready. Reopen app",41);
                a.send(b"DONE");
                a.keep_screen_on(false);
                loop {if let Some(e)=a.event(500) {if e.kind==BUTTON || e.kind==TOUCH_DOWN {return 0}}}
            }
            if id>40 || id!=complete {continue}
            let b=[b'd',b'0'+id/10,b'0'+id%10];
            let name=if id==40 {"v4tbl"} else {unsafe{core::str::from_utf8_unchecked(&b)}};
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
                0 if m.len()==3 => {
                    active=id;
                    if a.file_read(name,0,data)==size as i32 && valid(data,hash) {1}
                    else {data.fill(0);0}
                }
                1 if active==id && m.len()>5 && m.len()<=125 => {
                    let pos=u16::from_le_bytes([m[3],m[4]]) as usize*120;
                    if let Some(dst)=data.get_mut(pos..pos+m.len()-5) {dst.copy_from_slice(&m[5..]);}
                    continue
                }
                2 if active==id && m.len()==3 && valid(data,hash) => {
                    let mut ok=true;
                    for (i,c) in data.chunks(cmf_wp2_app::FILE_CHUNK).enumerate() {
                        if a.file_write(name,c,i>0)!=c.len() as i32 {ok=false;break}
                    }
                    if ok && a.file_read(name,0,data)==size as i32 && valid(data,hash) {1} else {2}
                }
                _=>0,
            };
            if status==1 {
                complete+=1;
                active=255;
                screen(a,"Installing data",complete as u16);
            }
            a.send(&[0xda,m[1],id,status]);
        }
    }
}
