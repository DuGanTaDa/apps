#include <stdint.h>
/* The same nearest-neighbor transform as floor(x*8/9), floor(y*20/27).
   Expand eight source indices in one pass and copy repeated output rows. */
void panel(uint16_t *frame,const uint8_t *idx,const uint8_t *pal) {
    uint16_t lut[256];
    for(int i=0;i<256;i++,pal+=3)
        lut[i]=((pal[0]>>3)<<11)|((pal[1]>>2)<<5)|(pal[2]>>3);
    for(int y=0;y<466;y++){
        uint16_t *line=frame+y*466;
        int v=y-98;
        if((unsigned)v>=270) {
            for(int x=0;x<466;x++)line[x]=0;
            continue;
        }
        for(int x=0;x<53;x++) line[x]=line[465-x]=0;
        uint16_t *d=line+53;
        int sy=v*20/27;
        if(v && sy==(v-1)*20/27) {
            for(int x=0;x<360;x++)d[x]=d[x-466];
            continue;
        }
        const uint8_t *s=idx+320*sy;
        for(int i=0;i<40;i++,s+=8,d+=9) {
            d[0]=d[1]=lut[s[0]]; d[2]=lut[s[1]]; d[3]=lut[s[2]];
            d[4]=lut[s[3]]; d[5]=lut[s[4]]; d[6]=lut[s[5]];
            d[7]=lut[s[6]]; d[8]=lut[s[7]];
        }
    }
}
