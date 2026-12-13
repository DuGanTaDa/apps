"""Shared v4 packer. IDs are part of the on-disk format, independent of link order."""
import struct
from elftools.elf.elffile import ELFFile
from wp2apps import package

TABLE_TAG = 'f86f451c0b3d4f6ef884edc4c15da5c2d64c93d43345958fafc44ce5017c382e'
ARCHIVE_SHA256 = '4468ec8b5a322d515f8e9fa924ead4fe72ae6b927293a1e89818ba770666ff4c'
CALLBACKS = {
    'M_DrawMainMenu': 30289,
    'M_Episode': 30325,
    'M_DrawEpisode': 30369,
    'M_ChooseSkill': 30405,
    'M_DrawNewGame': 30477,
    'A_KeenDie': 36429,
    'A_Look': 36701,
    'A_Chase': 36997,
    'A_FaceTarget': 37389,
    'A_PosAttack': 37493,
    'A_SPosAttack': 37953,
    'A_CPosAttack': 38105,
    'A_CPosRefire': 38241,
    'A_SpidRefire': 38317,
    'A_BspiAttack': 38393,
    'A_TroopAttack': 38693,
    'A_SargAttack': 39377,
    'A_HeadAttack': 39473,
    'A_CyberAttack': 39589,
    'A_BruisAttack': 39621,
    'A_SkelMissile': 39737,
    'A_Tracer': 39801,
    'A_SkelWhoosh': 40269,
    'A_SkelFist': 40309,
    'A_VileChase': 40569,
    'A_VileStart': 40965,
    'A_StartFire': 40981,
    'A_FireCrackle': 41013,
    'A_Fire': 41045,
    'A_VileTarget': 41469,
    'A_VileAttack': 41521,
    'A_FatRaise': 41853,
    'A_FatAttack1': 41885,
    'A_FatAttack2': 41989,
    'A_FatAttack3': 42093,
    'A_SkullAttack': 42245,
    'A_PainAttack': 42649,
    'A_PainDie': 42677,
    'A_Scream': 42729,
    'A_XScream': 42869,
    'A_Pain': 42885,
    'A_Fall': 42909,
    'A_Explode': 42919,
    'A_BossDeath': 42929,
    'A_Hoof': 44185,
    'A_Metal': 44217,
    'A_BabyMetal': 44249,
    'A_OpenShotgun2': 44281,
    'A_LoadShotgun2': 44301,
    'A_CloseShotgun2': 44321,
    'A_BrainAwake': 44353,
    'A_BrainPain': 44469,
    'A_BrainScream': 44489,
    'A_BrainExplode': 44665,
    'A_BrainDie': 44793,
    'A_BrainSpit': 44821,
    'A_SpawnSound': 44969,
    'A_SpawnFly': 45001,
    'A_PlayerScream': 45549,
    'A_WeaponReady': 59417,
    'A_ReFire': 59677,
    'A_CheckReload': 59717,
    'A_Lower': 59721,
    'A_Raise': 59773,
    'A_GunFlash': 59821,
    'A_Punch': 59865,
    'A_Saw': 60069,
    'A_FireMissile': 60333,
    'A_FireBFG': 60373,
    'A_FirePlasma': 60413,
    'A_FirePistol': 60721,
    'A_FireShotgun': 60829,
    'A_FireShotgun2': 60937,
    'A_FireCGun': 61181,
    'A_Light0': 61357,
    'A_Light1': 61365,
    'A_Light2': 61373,
    'A_BFGSpray': 61381,
    'A_BFGsound': 61525,
}

def pack(L, ELF, ARCHIVE, llvm, run, app_version=4):
    import hashlib,zlib
    with ELF.open('rb') as f:
        elf=ELFFile(f)
        sym={s.name:s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
        assert sym['APP_BASE']==0
        w=elf.get_section_by_name('.work')
        assert w['sh_addr']==0x100000 and w['sh_flags']==3
        mem=w.data()
        fix=[]
        for rel in elf.get_section_by_name('.rel.work').iter_relocations():
            off=rel['r_offset']-0x100000
            assert rel['r_info_type']==2 and off%4==0 and 0<=off<=len(mem)-4
            x,=struct.unpack_from('<I',mem,off)
            assert x<package.APP_SIZE or 0x100000<=x<=0x100000+len(mem)
            fix.append(off)
    app=L/'app.elf'
    run(llvm/'llvm-objcopy.exe','--remove-section=.work','--remove-section=.rel.work',ELF,app)
    run(llvm/'llvm-objcopy.exe','-O','binary','--set-section-flags','.data=alloc,load,contents',app,L/'app.bin')
    img=bytearray((L/'app.bin').read_bytes())
    obj=app.read_bytes()
    rel=package.relocations(obj)
    for r in rel:
        x,=struct.unpack_from('<I',img,r)
        assert x<=len(img),(r,x)
    used=(max(len(mem.rstrip(b'\0')),max(fix)+4)+3)&~3
    # Encode stable IDs on disk and ship the actual Thumb offsets in the app.
    addresses = {sym[name]: token for name, token in CALLBACKS.items()}
    if len(addresses) != len(CALLBACKS):
        raise ValueError("Ambiguous callback symbols")
    mem = bytearray(mem)
    for off in fix:
        value, = struct.unpack_from('<I', mem, off)
        if value < 0x100000:
            if value not in addresses:
                raise ValueError(f"Unregistered callback at {value:#x}")
            struct.pack_into('<I', mem, off, addresses[value])
    pos = sym['CALLBACKS']
    for address, token in addresses.items():
        if not (address & 1 and address < len(img)):
            raise ValueError("Invalid Thumb function address")
        if img[pos:pos+8] != struct.pack('<II', 0xfeed1247, 0xfeed1247):
            raise ValueError("Callback array does not match the pack schema")
        struct.pack_into('<II', img, pos, token, address)
        pos += 8
    raw=mem[:used]+struct.pack(f'<{len(fix)}I',*sorted(fix))
    assert len(raw)<=len(mem)
    packed=zlib.compress(raw,level=9,wbits=-15)
    if hashlib.blake2s(packed).hexdigest() != TABLE_TAG:
        raise ValueError("Incompatible table format. Review data schema before changing the pack.")
    spec=struct.pack('<4I',(len(mem)+7)&~7,len(packed),len(raw),len(fix))+hashlib.blake2s(packed).digest()
    pos=sym['TABLE_SPEC']
    assert img[pos:pos+48]==struct.pack('<I',0xa9721845)*12
    img[pos:pos+48]=spec
    d=ARCHIVE.read_bytes()
    if hashlib.sha256(d).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Game archive differs from the published pack")
    pos=sym['BANK_HASH']
    assert img[pos:pos+1280]==struct.pack('<I',0xceb15ece)*320
    img[pos:pos+1280]=b''.join(hashlib.blake2s(d[i:i+131072]).digest() for i in range(0,len(d),131072))
    entry=package.check_elf(img,obj)
    abi=package.abi_minor(img,obj)
    from launcher import with_icon
    img, entry, rel = with_icon(img, sym, rel)
    pkg=package.pack(bytes(img),name='CMF Doom',kind=0,version=app_version,entry=entry,relocs=rel,abi_minor=abi)
    print('Lite',len(img),'image',len(rel),'relocs',len(pkg),'package',len(packed),'tables',len(mem),'state')
    assert len(pkg)<=131072 and package.parse(pkg).image==img
    (L/'doom-lite.wp2app').write_bytes(pkg)
