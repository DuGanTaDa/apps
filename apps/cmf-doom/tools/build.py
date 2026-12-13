import os, sys, subprocess as sp, shutil, struct
from pathlib import Path
from assets import ROOT, OUT, ARCHIVE, HEADER, Reader, SIZE, verify
os.chdir(ROOT)
DEPS=Path(os.environ['WP2_BUILD_DEPS'])
sys.path.insert(0,str(DEPS/'sdk/src'))
cached_zig=DEPS/'deps/ziglang/zig.exe'
zig=os.environ.get('WP2_ZIG') or (cached_zig if cached_zig.is_file() else 'zig')
llvm=Path(sp.check_output(['rustc','--print','sysroot'],text=True).strip())/'lib/rustlib/x86_64-pc-windows-msvc/bin'
arm='thumbv7em-none-eabi'

def run(*a,**kw): sp.run(list(map(str,a)),check=True,**kw)

def prepare():
    import metadata_wp2
    with Reader() as r: wad=r.read(0,SIZE)
    metadata_wp2.generate(wad,verify(wad),OUT/'lookup.h')
    with ARCHIVE.open('rb') as f: *_,sha,crc=HEADER.unpack(f.read(HEADER.size))
    (OUT/'identity.h').write_text('#define ARCHIVE_BYTES %d\n#define INDEX_CRC %du\nstatic const unsigned char digest[32]={%s};\n'%(ARCHIVE.stat().st_size,crc,','.join(map(str,sha))))
    h=(DEPS/'pure/PureDOOM.h').read_text(encoding='utf8')
    # The platform consumes screens[0] directly. V_Init already allocated four screens.
    for old,new in [
        ('int mb_used = 6 * (sizeof(void*) / 4);','static unsigned zone_budget;'),
        ('mb_used * 1024 * 1024','zone_budget'),
        ('screen_buffer = doom_malloc(SCREENWIDTH * SCREENHEIGHT);','screen_buffer = 0;'),
        ('final_screen_buffer = doom_malloc(SCREENWIDTH * SCREENHEIGHT * 4);','final_screen_buffer = 0;'),
        ('screens[0] = (unsigned char*)doom_malloc(SCREENWIDTH * SCREENHEIGHT);','/* reuse V_Init */'),
        ('(S_sfx[i].link - S_sfx) / sizeof(sfxinfo_t)','S_sfx[i].link - S_sfx')]:
        if old not in h: raise RuntimeError(old)
        h=h.replace(old,new)
    from optimize import adapt
    h=metadata_wp2.apply(adapt(h))
    (OUT/'engine.h').write_text('/* DOOM-WP2 modified copy, see tools/build.py */\n'+h,encoding='utf8')

