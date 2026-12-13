/* DWP1 reader, shared by Windows and ARM. All offsets are little endian. */
#include <stdint.h>
#include "tinf.h"
enum { BLK=16384, TOTAL=11159840, NB=(TOTAL+BLK-1)/BLK, SLOTS=4 };
typedef struct { uint32_t offset,len,crc; } Extent;
typedef struct {
    uint32_t magic,size,block,count;
    uint8_t sha[32];
    uint32_t crc;
    Extent items[NB];
} Index;
_Static_assert(sizeof(Index)==8236, "archive layout");
typedef struct {
    Index ix;
    uint8_t packed[BLK], decoded[SLOTS][BLK];
    unsigned ids[SLOTS], ages[SLOTS], clock;
} Cache;
static Cache *cache;
static unsigned misses;
static int (*io)(int file,int op,unsigned offset,void *buf,unsigned len);
/* Build once per mount to keep the polynomial and byte order explicit. */
static uint32_t crc_lut[256];
static void init_crc(void) {
    for(unsigned i=0;i<256;i++) {
        uint32_t v=i;
        for(int j=0;j<8;j++) v=(v>>1) ^ ((0u-(v&1)) & 0xedb88320u);
        crc_lut[i]=v;
    }
}
static uint32_t check(const void *p, unsigned n) {
    const uint8_t *s=p;
    uint32_t v=~0u;
    while(n--) v=(v>>8)^crc_lut[(v^*s++)&255];
    return ~v;
}
#include "identity.h"
static int mount(void) {
    init_crc();
    Index *ix=&cache->ix;
    if(io(0,0,0,ix,sizeof *ix)!=sizeof *ix || ix->magic!=0x31505744 ||
       ix->size!=TOTAL || ix->block!=BLK || ix->count!=NB ||
       ix->crc!=INDEX_CRC || check(ix->items,NB*12)!=ix->crc) return 0;
    for(int i=0;i<32;i++) if(ix->sha[i]!=digest[i]) return 0;
    unsigned next=sizeof *ix;
    for(unsigned i=0;i<NB;i++) {
        Extent e=ix->items[i];
        if(e.offset!=next || !e.len || e.len>BLK || e.len>TOTAL-i*BLK) return 0;
        next+=e.len;
    }
    return next==ARCHIVE_BYTES;
}
static int fetch(unsigned pos,void *out,unsigned n) {
    if(pos>TOTAL || n>TOTAL-pos) return 0;
    uint8_t *dst=out;
    while(n) {
        unsigned id=pos/BLK, start=pos%BLK, slot=0;
        for(unsigned j=0;j<SLOTS;j++) {
            if(cache->ids[j]==id+1) {slot=j; break;}
            if(cache->ages[j]<cache->ages[slot]) slot=j;
        }
        uint8_t *data=cache->decoded[slot];
        if(cache->ids[slot]!=id+1) {
            ++misses;
            cache->ids[slot]=0;
            Extent e=cache->ix.items[id];
            unsigned expected=(id==NB-1)?TOTAL-id*BLK:BLK, got=expected;
            void *p=e.len==expected?data:cache->packed;
            if(io(0,0,e.offset,p,e.len)!=(int)e.len) return 0;
#ifndef _WIN32
            if(loading_map) refill();
#endif
            if(p!=data && tinf_uncompress(data,&got,p,e.len)!=TINF_OK) return 0;
            if(got!=expected || check(data,got)!=e.crc) return 0;
            cache->ids[slot]=id+1;
        }
        cache->ages[slot]=++cache->clock;
        unsigned k=BLK-start;
        if(k>n) k=n;
        for(unsigned j=0;j<k;j++) *dst++=data[start+j];
        n-=k; pos+=k;
    }
    return 1;
}

