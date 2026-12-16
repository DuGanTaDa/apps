"""Build a separate direct-to-level ARM target. Keep full release untouched."""
from build import *
import re
from elftools.elf.elffile import ELFFile
from wp2apps import package
L=OUT/'release'
L.mkdir(exist_ok=True)
target=['-target','thumb-freestanding-eabi','-mcpu=cortex_m4+no_movt','-mfloat-abi=soft']
flags=['-Oz','-fno-pic','-std=c11','-fwrapv','-fno-strict-aliasing','-ffreestanding','-fno-stack-protector','-ffunction-sections','-fdata-sections','-DNDEBUG','-Wno-everything','-Ilocal','-Isrc','-I'+str(DEPS/'tinf/src')]
exports='boot key tick query palette pixels mix16'.split()

def source():
    h=(OUT/'engine.h').read_text(encoding='utf8')
    def body(name,code):
        nonlocal h
        m=re.search(r'(?m)^\w+\s+'+name+r'\([^;\n]*\)\s*\n\{',h)
        if not m: raise ValueError(name)
        h=h[:m.end()]+'\n'+code+h[h.index('\n}',m.end()):]
    body('D_DoomMain','''
    gamemode=registered;
    D_AddFile("doom.wad");
    V_Init(); M_LoadDefaults(); Z_Init(); W_InitMultipleFiles(wadfiles);
    extern int screenblocks,detailLevel; screenblocks=10; detailLevel=0;
    R_Init(); P_Init(); I_Init();
    ticdup=1; playeringame[0]=1; singletics=1;
    S_Init(snd_SfxVolume,0); HU_Init(); ST_Init();
    G_InitNew(sk_medium,1,1); I_InitGraphics();
    ''')
    body('D_DoomLoop','''
    I_StartTic(); D_ProcessEvents();
    G_BuildTiccmd(&netcmds[0][maketic % BACKUPTICS]);
    M_Ticker(); G_Ticker(); gametic++; maketic++;
    S_UpdateSounds(players[0].mo); D_Display();
    ''')
    body('D_Display','''
    if(setsizeneeded) R_ExecuteSetViewSize();
    if(gamestate!=GS_LEVEL){
        I_SetPalette(W_CacheLumpName("PLAYPAL",PU_CACHE));
        if(gamestate==GS_INTERMISSION) WI_Drawer(); else F_Drawer();
        M_Drawer(); return;
    }
    ST_Drawer(false,true);
    if(automapactive) AM_Drawer(); else R_RenderPlayerView(&players[0]);
    HU_Drawer(); M_Drawer();
    ''')
    body('G_Ticker','''
    if(gameaction==ga_newgame) G_DoNewGame();
    else if(players[0].playerstate==PST_REBORN || gameaction==ga_loadlevel) G_DoLoadLevel();
    if(gameaction==ga_completed) G_DoCompleted();
    if(gameaction==ga_victory) F_StartFinale();
    if(gameaction==ga_worlddone) G_DoWorldDone();
    players[0].cmd=netcmds[0][gametic%BACKUPTICS];
    if(gamestate==GS_INTERMISSION){WI_Ticker();return;}
    if(gamestate==GS_FINALE){F_Ticker();return;}
    P_Ticker(); ST_Ticker(); AM_Ticker(); HU_Ticker();
    ''')
    body('G_Responder','''
    if(gamestate==GS_LEVEL && AM_Responder(ev)) return true;
    if((unsigned)ev->data1<256 && (ev->type==ev_keydown || ev->type==ev_keyup))
        gamekeydown[ev->data1]=ev->type==ev_keydown;
    return true;
    ''')
    body('doom_force_update','D_DoomLoop();')
    body('M_CheckParm','return 0;')
    body('I_Error','doom_exit(74);')
    h=h.replace('static anim_t_wi_stuff* anims_wi_stuff','static anim_t_wi_stuff* volatile anims_wi_stuff')
    # Retain original single-player transitions, map screens and endings.
    for fn in ('WI_updateDeathmatchStats','WI_updateNetgameStats','WI_drawDeathmatchStats','WI_drawNetgameStats','WI_initDeathmatchStats','WI_initNetgameStats','F_CastTicker','F_CastDrawer','F_StartCast'):
        body(fn,'')
    h=h.replace('ep_end,                // # of menu items','3,                // # of menu items').replace('&MainDef,                // previous menu','0,                // previous menu')
    body('M_Episode','epi=choice; M_SetupNextMenu(&NewDef);')
    body('M_ChooseSkill','G_DeferedInitNew(choice,epi+1,1); M_ClearMenus();')
    body('M_StartControlPanel','menuactive=1; M_SetupNextMenu(&EpiDef);')
    body('M_Responder','''
    if(ev->type!=ev_keydown) return false;
    int k=ev->data1;
    if(!menuactive) {
        if(k!=27) return false;
        if(gamestate!=GS_INTERMISSION) M_StartControlPanel();
        return true;
    }
    int n=currentMenu->numitems;
    if(k==27) {
        if(currentMenu==&NewDef) M_SetupNextMenu(&EpiDef);
        else M_ClearMenus();
    } else if(k==KEY_UPARROW) itemOn=(itemOn+n-1)%n;
    else if(k==KEY_DOWNARROW) itemOn=(itemOn+1)%n;
    else if(k==13) {currentMenu->lastOn=itemOn;currentMenu->menuitems[itemOn].routine(itemOn);}
    return true;
    ''')
    body('M_Drawer','''
    if(!menuactive)return;
    currentMenu->routine();
    int x=currentMenu->x,y=currentMenu->y;
    for(int i=0;i<currentMenu->numitems;i++)
        V_DrawPatchDirect(x,y+i*LINEHEIGHT,0,W_CacheLumpName(currentMenu->menuitems[i].name,PU_CACHE));
    V_DrawPatchDirect(x+SKULLXOFF,y-5+itemOn*LINEHEIGHT,0,W_CacheLumpName(skullName[whichSkull],PU_CACHE));
    ''')
    body('ST_Responder','return false;')
    body('M_LoadDefaults','''
    for(int i=0; i<numdefaults; i++)
        if(defaults[i].defaultvalue==0xFFFF) *defaults[i].text_location=defaults[i].default_text_value;
        else *defaults[i].location=defaults[i].defaultvalue;
    ''')
    for f in ('S_ChangeMusic','S_StopMusic','NetUpdate','M_SaveDefaults','D_QuitNetGame'):
        body(f,'')
    h=re.sub(r'(?m)^([ \t]*)doom_print\([^\n;]*\);',r'\1(void)0;',h)
    h='static unsigned zone_budget;\n'+h
    # Store the exact pitch steps as data instead of hundreds of instructions.
    pitch=re.findall(r'(?m)^    steptablemid\[(-?\d+)\] = (\d+);',h)
    assert [int(i) for i,_ in pitch]==list(range(-128,128))
    body('I_SetChannels','static const int pitch[256]={'+','.join(v for _,v in pitch)+'}; doom_memcpy(steptable,pitch,sizeof(pitch));')
    # Wipes and screenshots are absent. Only view and intermission screens are used.
    body('V_Init',"""
    screens[0]=I_AllocLow(2*SCREENWIDTH*SCREENHEIGHT);
    screens[1]=screens[0]+SCREENWIDTH*SCREENHEIGHT;
    """)
    # Use the existing zone cache under memory pressure. A sample may only become
    # purgeable once no other mixer channel owns it. Mixer callbacks never read NAND.
    h=h.replace('void I_InitSound()\n{','void I_InitSound()\n{\n    if(zone_budget<2500000) return;')
    h=h.replace('    static unsigned char *seen[NUMSFX];',"""
    if(zone_budget<2500000){*len=size-8; return sfx+8;}
    static unsigned char *seen[NUMSFX];""")
    h=h.replace('    channels[slot] = (unsigned char*)S_sfx[sfxid].data;',"""
    if(zone_budget<2500000) {
        static unsigned char *held[NUM_CHANNELS];
        unsigned char *old=held[slot];
        held[slot]=0;
        channels[slot]=0;
        if(old) {
            int j;
            for(j=0;j<NUM_CHANNELS;j++) if(held[j]==old)break;
            if(j==NUM_CHANNELS) Z_ChangeTag(old-8,PU_CACHE);
        }
        sfxinfo_t *snd=&S_sfx[sfxid];
        if(snd->link)snd=snd->link;
        channels[slot]=held[slot]=getsfx(snd->name,&lengths[sfxid]);
    } else channels[slot] = (unsigned char*)S_sfx[sfxid].data;""")
    (L/'engine.h').write_text(h,encoding='utf8')
    (L/'lookup.h').write_text((OUT/'lookup.h').read_text().replace('static const','static volatile'))
    c=Path('src/port.c').read_text().replace('#include "music.h"','''
API void mix16(int16_t *p,int n) {
    static short *s;
    static unsigned frac,k=512;
    while(n--) {
        if(k==512){s=doom_get_sound_buffer();k=0;}
        *p++=(s[2*k]+s[2*k+1])/2;
        if((frac+=11025)>=16000){frac-=16000;k++;}
    }
}
''')
    c=c.replace('bytes-464*1024','bytes-336*1024')
    c=c[:c.index('    const char *base=name;')]+'''    if(doom_strcmp(name,"doom.wad") || *mode!='r' || files[0].open)return 0;
    files[0]=(Handle){0,0,TOTAL,1};
    return files;
'''+c[c.index('}',c.index('    return files+id;')):]
    c=c[:c.index('case 0:return gameepisode;')]+'''case 3:return menuactive;
        case 6:return gamestate==GS_LEVEL;
        '''+c[c.index('case 13:{'):]
    c=c.replace('case 6:return gamestate==GS_LEVEL;', 'case 6:return gamestate==GS_INTERMISSION?2:gamestate==GS_LEVEL;')
    import score_build
    h,c=score_build.adapt(h,c,L)
    (L/'engine.h').write_text(h,encoding='utf8')
    (L/'game.c').write_text(c)

def compile_game():
    source()
    # Relative source paths keep C assertion strings out of the temp directory.
    generated = L.relative_to(ROOT)
    run(zig,'cc',*target,*flags,'-I'+str(generated),'-frwpi','-fwritable-strings',
        '-S',generated/'game.c','-o',generated/'game.s')
    s=(L/'game.s').read_text()
    # Form one r9-relative data segment from the reachable writable objects.
    parts=re.split(r'(?m)(?=^\t\.section\t)',s)
    syms={name:i for i,v in enumerate(parts) for name in re.findall(r'(?m)^([\w.$]+):',v)}
    todo=[syms[f] for f in exports]
    seen=set()
    while todo:
        i=todo.pop()
        if i in seen:continue
        seen.add(i)
        todo.extend(syms[k] for k in re.findall(r'[\w.$]+',re.sub(r'(?m)^\s*\.(?:type|globl|addrsig_sym|ascii\w*)[^\n]*|@[^\n]*','',parts[i])) if k in syms)
    code=[parts[0]]
    data=[]
    for i in sorted(seen-{0}):
        part=parts[i]
        if part.startswith(('\t.section\t.data','\t.section\t.bss')):
            data.append(part)
        else:code.append(part)
    code.append('\n.section .work,"aw",%progbits\n.p2align 3\n.Lwork:\n')
    for v in sorted(data,key=lambda x:x.startswith('\t.section\t.bss')):
        code.append(v.split('\n',1)[1])
    s=re.sub(r'([\w.$]+)\(sbrel\)',r'\1-.Lwork',''.join(code))
    for f in exports:
        pre='sub sp,#8\nldr r4,[sp,#24]\nstr r4,[sp]' if f=='boot' else ''
        post='add sp,#8' if f=='boot' else ''
        s+=f'''
.section .text.lite_{f},"ax",%progbits
.globl lite_{f}
.thumb
.thumb_func
lite_{f}:
push {{r4,r5,r9,lr}}
{pre}
ldr r4,=WP
ldr r9,[r4]
bl {f}
{post}
pop {{r4,r5,r9,pc}}
.ltorg
'''
    (L/'lite.s').write_text(s)
    run(zig,'cc',*target,'-c',L/'lite.s','-o',L/'game.o')
    for p in ['src/lite_hash.c','src/panel.c',DEPS/'tinf/src/tinflate.c']:
        run(zig,'cc',*target,*flags,'-c',p,'-o',L/(Path(p).stem+'.o'))
    run(llvm/'llvm-size.exe',L/'game.o')



ELF=L/'target'/arm/'release/doom-lite'
def link():
    ld=(DEPS/'sdk/sdk/cmf-wp2-app/app.ld').read_text().replace('  APP (','  WORK (rw) : ORIGIN = 0x100000, LENGTH = 512K\n  APP (')
    ld=ld.replace('KEEP(*(.entry))','APP_BASE = .; KEEP(*(.entry))').replace('/DISCARD/','.work : { KEEP(*(.work)) } > WORK\n  /DISCARD/')
    from launcher import icon_script
    (L/'game.ld').write_text(icon_script(ld))
    (L/'Cargo.toml').write_text(Path('Cargo.toml').read_text().replace('cmf-doom','doom-lite').replace('local/sdk',str(DEPS/'sdk').replace('\\','/')))
    rs=Path('src/main.rs').read_text().replace('FILE_CHUNK, ','')
    rs=rs[:rs.index('// Synchronous')]+rs[rs.index('#[no_mangle]'):]
    rs=rs[:rs.index('const FILES')]+Path('src/lite_io.rs').read_text()+rs[rs.index('fn draw'):]
    last=ARCHIVE.stat().st_size-39*131072
    assert 0<last<=131072
    setup=Path('src/lite_setup.rs').read_text().split('fn screen(',1)[0]
    rs+=f'\nconst LAST_BANK:usize={last};\n'+setup+Path('src/v4_setup.rs').read_text()
    rs=rs.replace('    let Ok(mut display)', '''
    let mut saved=[0u8;32];
    let tag=unsafe {addr_of_mut!(TABLE_SPEC).cast::<u8>().add(16).cast::<[u8;32]>().read_volatile()};
    a.keep_screen_on(true);
    if a.file_read("ready",0,&mut saved)!=32 || saved!=tag {
        let Ok(mut space)=mem.take(BANK..=BANK) else {return -12};
        return setup(a,space.as_mut_slice(),&tag)
    }
    screen(a,"Loading Hangar",0);
    let Ok(mut display)''')
    rs=rs.replace('3014656..=','2380000..=').replace('let ram = arena.as_mut_slice();','let Some(ram)=tables(a,arena.as_mut_slice()) else {return -5};')
    # If the standard loader cannot provide our minimum, report available KiB
    # as -10xxx/-11xxx/-12xxx. Direct display already owns the canvas.
    rs=rs.replace("        return -12;\n    };","""        if let Ok(stats)=mem.stats(){
            return -10000 - (stats.grantable_bytes/1024) as i32;
        }
        return -12;
    };""")
    rs=rs[:rs.index('    if unsafe { query(10)')]+rs[rs.index('    if menu {'):]
    rs=rs[:rs.index('                    if held == 97')]+rs[rs.index('                    press(held, true);'):]
    rs=rs.replace('if unsafe { query(6) == 0 } {','if unsafe { query(6)==2 } {return 157;}\n    if unsafe { query(6) == 0 } {')
    import score_build
    rs=score_build.adapter(rs)
    for f in exports:
        rs=rs.replace('    fn '+f+'(',f'    #[link_name="lite_{f}"]\n    fn '+f+'(')
    (L/'src').mkdir(exist_ok=True)
    (L/'src/main.rs').write_text(rs)
    rustflags = ['-Ctarget-feature=+no-movt', '-Clink-arg=-Tgame.ld',
                 '-Clink-arg=--emit-relocs', '-Clink-arg=-Map=game.map',
                 f'--remap-path-prefix={ROOT}=/build',
                 f'--remap-path-prefix={DEPS / "sdk"}=/sdk']
    env = dict(os.environ, CARGO_ENCODED_RUSTFLAGS='\x1f'.join(rustflags))
    run('cargo','rustc','--offline','--release','--target',arm,'--',*[f'-Clink-arg={s}.o' for s in ('game','tinflate','lite_hash','panel')],env=env,cwd=L)
    run(llvm/'llvm-size.exe','-A',ELF)
def pack(app_version=4):
    import v4_pack
    v4_pack.pack(L, ELF, ARCHIVE, llvm, run, app_version)

if __name__=='__main__':
    if 'pack' not in sys.argv:
        if 'link' not in sys.argv:compile_game()
        link()
    pack()
