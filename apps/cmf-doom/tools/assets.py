"""Lossless registered IWAD archive. All generated output stays under local/."""
import hashlib, struct, zlib
from pathlib import Path
from collections import OrderedDict
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'local'
ARCHIVE = OUT/'doom.dwp'
SHA = 'ff2c301b8719465a6e386a512bfa319931b7f64ea517d337c5a47afe03951902'
MD5 = '1cd63c5ddff1bf8ce844237f580e9cf3'
SIZE, BLOCK = 11159840, 16384
COUNT = (SIZE+BLOCK-1)//BLOCK
HEADER = struct.Struct('<4sIII32sI')
ENTRY = struct.Struct('<III')

def configure(root, working):
    global ROOT, OUT, ARCHIVE
    ROOT, OUT = root, working
    ARCHIVE = OUT/'doom.dwp'

def require(condition, message):
    if not condition:
        raise ValueError(message)

def directory(b):
    magic,n,d = struct.unpack_from('<4sII',b)
    require(magic==b'IWAD' and n==2194 and 12<=d<=len(b)-16*n,'bad directory')
    rows = list(struct.iter_unpack('<II8s',b[d:d+n*16]))
    for i,(x,l,name) in enumerate(rows):
        require(x<=len(b) and l<=len(b)-x,f'bad lump {i}')
    return rows

def verify(b):
    require(len(b)==SIZE,'length')
    rows=directory(b)
    require(hashlib.sha256(b).hexdigest()==SHA and hashlib.md5(b).hexdigest()==MD5,'wrong IWAD')
    return rows

class Reader:
    def __init__(self,path=None):
        path = ARCHIVE if path is None else path
        self.file=path.open('rb')
        self.cache=OrderedDict()
        try:
            m,l,s,n,h,c=HEADER.unpack(self.file.read(HEADER.size))
            require((m,l,s,n,h)==(b'DWP1',SIZE,BLOCK,COUNT,bytes.fromhex(SHA)),'header')
            idx=self.file.read(n*12)
            require(len(idx)==n*12 and zlib.crc32(idx)==c,'index checksum')
            self.entries=list(ENTRY.iter_unpack(idx))
            end=HEADER.size+n*12
            for i,(off,size,_) in enumerate(self.entries):
                require(off==end and 0<size<=min(BLOCK,SIZE-i*BLOCK),'index range')
                end+=size
            require(path.stat().st_size==end,'archive extent')
        except Exception:
            self.file.close()
            raise
    def __enter__(self): return self
    def __exit__(self,*args): self.file.close()
    def block(self,i):
        if i not in self.cache:
            offset,length,crc=self.entries[i]
            self.file.seek(offset)
            b=self.file.read(length)
            expected=min(BLOCK,SIZE-i*BLOCK)
            if length<expected:
                dec=zlib.decompressobj(-15)
                b=dec.decompress(b,expected+1)
                require(dec.eof and not dec.unused_data,'stream')
            require(len(b)==expected and zlib.crc32(b)==crc,'block checksum')
            if len(self.cache)==4: self.cache.popitem(last=False)
            self.cache[i]=b
        self.cache.move_to_end(i)
        return self.cache[i]
    def read(self,pos,length):
        require(0<=pos<=SIZE and 0<=length<=SIZE-pos,'read range')
        out=bytearray()
        while length:
            i,j=divmod(pos,BLOCK)
            count=min(BLOCK-j,length)
            out+=self.block(i)[j:j+count]
            pos+=count
            length-=count
        return bytes(out)
