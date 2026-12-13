"""Generate only lookup metadata locally from the verified registered IWAD."""
import struct

def generate(wad,rows,out):
    ids={name.rstrip(b'\0'):i for i,(_,_,name) in enumerate(rows)}
    def lump(i):
        pos,size,_=rows[i]
        return wad[pos:pos+size]
    first,last=ids[b'S_START']+1,ids[b'S_END']
    assert first<last
    sprites=[]
    for i in range(first,last):
        width,_,left,top=struct.unpack_from('<4h',lump(i))
        sprites.append((width,left,top))
    names=lump(ids[b'PNAMES'])
    assert len(names)==4+8*struct.unpack_from('<I',names)[0]
    patches={ids[n.rstrip(b'\0').upper()] for n, in struct.iter_unpack('8s',names[4:]) if n.rstrip(b'\0').upper() in ids}
    base=min(patches)
    records=[]
    offsets=[]
    for i in range(base,max(patches)+1):
        if i not in patches:
            records.append((0,0,0))
            continue
        data=lump(i)
        width=struct.unpack_from('<H',data)[0]
        cols=struct.unpack_from('<%dI'%width,data,8)
        assert width and max(cols)<min(len(data),65533)
        step=cols[1]-cols[0] if width>1 else 0
        if step>0 and all(x==cols[0]+k*step for k,x in enumerate(cols)):
            records.append((width,cols[0],step))
        else:
            records.append((width,len(offsets),0))
            offsets.extend(cols)
    def table(rows):return ',\n'.join('{'+','.join(map(str,r))+'}' for r in rows)
    out.write_text(f"""/* Private index derived from this build's IWAD. */
enum {{ SPR_FIRST={first}, SPR_COUNT={last-first}, PATCH_BASE={base}, PATCH_COUNT={len(records)} }};
static const short spr_meta[][3]={{
{table(sprites)}
}};
static const unsigned short patch_meta[][3]={{
{table(records)}
}};
static const unsigned short patch_off[]={{
{','.join(map(str,offsets))}
}};
""")
    print('Lookup bytes',6*len(sprites)+6*len(records)+2*len(offsets))

def apply(h):
    a=h.index('void R_GenerateLookup(int texnum)\n{')
    b=h.index('void R_InitSpriteLumps(void)\n{')
    c=h.index('// R_InitColormaps',b)
    tex=h[a:b]
    assert tex.count('realpatch = W_CacheLumpNum(patch->patch, PU_CACHE);')==1
    tex=tex.replace('realpatch = W_CacheLumpNum(patch->patch, PU_CACHE);','''unsigned id = (unsigned)patch->patch - PATCH_BASE;
        if (id >= PATCH_COUNT || !patch_meta[id][0]) I_Error("patch index");
        const unsigned short *meta = patch_meta[id];''').replace('SHORT(realpatch->width)','meta[0]').replace('LONG(realpatch->columnofs[x - x1])','(meta[2] ? meta[1]+(x-x1)*meta[2] : patch_off[meta[1]+x-x1])')
    spr=h[b:c]
    i=spr.index('        patch = W_CacheLumpNum')
    j=spr.index('\n    }',i)
    spr=spr[:i]+'''        if(firstspritelump!=SPR_FIRST || numspritelumps!=SPR_COUNT) I_Error("sprite index");
        spritewidth[i] = spr_meta[i][0] * FRACUNIT;
        spriteoffset[i] = spr_meta[i][1] * FRACUNIT;
        spritetopoffset[i] = spr_meta[i][2] * FRACUNIT;'''+spr[j:]
    return h[:a]+tex+spr+h[c:]
