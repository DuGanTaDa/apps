/* BLAKE2s-256, unkeyed. Verify the entire compressed data table before
 * expanding it or interpreting the offsets in its pointer fields. */
#include <stdint.h>
static const uint32_t iv[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,
    0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
static const uint8_t sigma[10][16]={
{0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15},
{14,10,4,8,9,15,13,6,1,12,0,2,11,7,5,3},
{11,8,12,0,5,2,15,13,10,14,3,6,7,1,9,4},
{7,9,3,1,13,12,11,14,2,6,5,10,4,0,15,8},
{9,0,5,7,2,4,10,15,14,1,11,12,6,8,3,13},
{2,12,6,10,0,11,8,3,4,13,7,5,15,14,1,9},
{12,5,1,15,14,13,4,10,0,7,6,3,9,2,8,11},
{13,11,7,14,12,1,3,9,5,0,15,4,8,6,2,10},
{6,15,14,9,11,3,0,8,12,2,13,7,1,4,10,5},
{10,2,8,4,7,6,1,5,15,11,9,14,3,12,13,0}};
#define ROT(x,n) (((x)>>(n))|((x)<<(32-(n))))
int verify_table(const uint8_t *p,unsigned len,const uint32_t *expected){
    uint32_t h[8],v[16],m[16],total=0;
    for(int i=0;i<8;i++) h[i]=iv[i];
    h[0]^=0x01010020;
    do {
        unsigned n=len>64?64:len;
        for(int i=0;i<16;i++) m[i]=0;
        for(unsigned i=0;i<n;i++) ((uint8_t*)m)[i]=*p++;
        len-=n; total+=n;
        for(int i=0;i<8;i++){v[i]=h[i];v[i+8]=iv[i];}
        v[12]^=total;
        if(!len)v[14]=~v[14];
        for(int r=0;r<10;r++) for(int i=0;i<8;i++){
            int t=i>>2, a=i&3,b=4+((i+t)&3),c=8+((i+2*t)&3),d=12+((i+3*t)&3);
            v[a]+=v[b]+m[sigma[r][2*i]];
            v[d]=ROT(v[d]^v[a],16);
            v[c]+=v[d]; v[b]=ROT(v[b]^v[c],12);
            v[a]+=v[b]+m[sigma[r][2*i+1]];
            v[d]=ROT(v[d]^v[a],8);
            v[c]+=v[d]; v[b]=ROT(v[b]^v[c],7);
        }
        for(int i=0;i<8;i++) h[i]^=v[i]^v[8+i];
    }while(len);
    for(int i=0;i<8;i++) if(h[i]!=expected[i]) return 0;
    return 1;
}

