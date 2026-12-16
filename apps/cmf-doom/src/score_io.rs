    if id>=1 && id<=7 && !p.is_null() && n<=128000 {
        let name=[b'g',b'3',b'0'+id as u8];
        let name=unsafe {core::str::from_utf8_unchecked(&name)};
        let data=unsafe{slice::from_raw_parts_mut(p,n)};
        if op==2 {
            for (i,c) in data.chunks(cmf_wp2_app::FILE_CHUNK).enumerate(){
                if api().file_write(name,c,i!=0)!=c.len() as i32 {return -5}
                refill();
            }
        }else{
            let mut pos=0;
            for c in data.chunks_mut(2048){
                if api().file_read(name,pos,c)!=c.len() as i32 {return -5}
                pos+=c.len();refill();
            }
        }
        return n as i32
    }

