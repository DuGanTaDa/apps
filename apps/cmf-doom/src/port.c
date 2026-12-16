/* DOOM-WP2. No host C runtime required. Engine and archive reside separately. */
#ifndef _WIN32
extern void refill(void);
#endif
static int loading_map;
#include "cache.h"
#include "lookup.h"
#define DOOM_IMPLEMENTATION
#include "engine.h"
#ifdef _WIN32
int _fltused=0;
#define API __declspec(dllexport)
#else
#define API
#endif
static void (*terminate)(int);
static unsigned ms;
static void timer(int *s,int *us){*s=1+ms/1000; *us=1000*(ms%1000);}
static uint8_t *pool;
static unsigned cap,used;
typedef struct { unsigned len,free; } Unit;
static void *allocmem(int size) {
    if(size<0 || (unsigned)size>cap) terminate(71);
    unsigned n=((unsigned)size+7)&~7u;
    if(!n) n=8;
    for(unsigned i=0;i<used;) {
        Unit *u=(Unit *)(pool+i);
        if(u->free && u->len>=n) {u->free=0; return u+1;}
        i+=sizeof(Unit)+u->len;
    }
    if(n+sizeof(Unit)>cap-used) terminate(72);
    Unit *u=(Unit *)(pool+used);
    u->len=n; u->free=0; used+=sizeof(Unit)+n;
    return u+1;
}
static void release(void *p){if(p) ((Unit*)p)[-1].free=1;}
typedef struct {int id,pos,len,open;} Handle;
static Handle files[8];
static void *openfile(const char *name,const char *mode) {
    const char *base=name;
    for(const char *p=name;*p;p++) if(*p=='/' || *p=='\\') base=p+1;
    int id=-1;
    if(!doom_strcmp(base,"doom.wad") && *mode=='r') id=0;
    if(!doom_strcmp(base,".doomrc")) id=1;
    if(doom_strlen(base)==12 && !doom_strncmp(base,"doomsav",7) &&
       base[7]>='0' && base[7]<='5' && !doom_strcmp(base+8,".dsg")) id=2+base[7]-'0';
    if(id<0 || files[id].open) return 0;
    int len=id==0?TOTAL:*mode=='w'?0:io(id,1,0,0,0);
    if(len<0 || (id && len>262144)) return 0;
    files[id]=(Handle){id,0,len,1};
    return files+id;
}
static void closefile(void *h){if(h)((Handle*)h)->open=0;}
static int readfile(void *h,void *p,int n) {
    Handle *f=h;
    if(n<0) return 0;
    if(n>f->len-f->pos)n=f->len-f->pos;
    if(!n)return 0;
    if(!f->id ? !fetch(f->pos,p,n) : io(f->id,0,f->pos,p,n)!=n) terminate(73);
    f->pos+=n;
    return n;
}
static int writefile(void *h,const void *p,int n) {
    Handle *f=h;
    if(!f->id || n<0 || n>262144-f->pos || io(f->id,2,f->pos,(void*)p,n)!=n)return 0;
    f->len=f->pos+=n; return n;
}
static int seekfile(void *h,int off,doom_seek_t origin) {
    Handle *f=h;
    int x=origin==DOOM_SEEK_END?f->len:origin==DOOM_SEEK_CUR?f->pos:0;
    if(off < -x || off>f->len-x) return -1;
    f->pos=x+off;return 0;
}
static int tellfile(void *h){return ((Handle*)h)->pos;}
static int endfile(void *h){return tellfile(h)>=((Handle*)h)->len;}
static char *envvar(const char *k){(void)k;return ".";}
static char *args[]={"doom",0};
API int boot(void *mem,unsigned bytes,int (*cb)(int,int,unsigned,void*,unsigned),
             void (*fatal)(int),void (*logfn)(const char*)) {
    if(bytes<sizeof(Cache)+512*1024 || ((uintptr_t)mem&7))return -12;
    pool=mem; cap=bytes; terminate=fatal; io=cb;
    cache=allocmem(sizeof(Cache));
    doom_memset(cache,0,sizeof(Cache));
    if(!mount())return -5;
    zone_budget=(bytes-464*1024)&~7u;
    doom_set_malloc(allocmem,release);
    doom_set_print(logfn);
    doom_set_gettime(timer);
    doom_set_exit(fatal);
    doom_set_getenv(envvar);
    doom_set_file_io(openfile,closefile,readfile,writefile,seekfile,tellfile,endfile);
    doom_init(1,args,0);
    return gamemode==registered?0:-6;
}
API void tick(void){ ms+=29; doom_force_update(); }
API void key(int k,int down){if(down)doom_key_down(k);else doom_key_up(k);}
API const uint8_t *pixels(void){return screens[0];}
API const uint8_t *palette(void){return screen_palette;}
API short *sound(void){return doom_get_sound_buffer();}
API unsigned midi(void){return doom_tick_midi();}
API int query(int i){
    switch(i){case 0:return gameepisode;case 1:return gamemap;case 2:return gametic;
        case 3:return menuactive;case 4:return used;case 5:return misses;
        case 6:return gamestate==GS_LEVEL;case 7:return numlumps;case 8:return is_wiping_screen;
        case 9:return players[0].health;
        case 10:return messageToPrint;
        case 11:return saveStringEnter;
        case 12:return saveCharIndex;
        case 13:{
            player_t *pl=&players[consoleplayer];
            for(int j=1;j<=7;j++){
                int w=(pl->readyweapon+j)%7;
                if(pl->weaponowned[w]) return '1'+w;
            }
            return '1';
        }default:return 0;}
}
#ifdef _WIN32
/* Native test entry. Select only the 32 tracks of this verified edition. */
API int test_track(int number) {
    if(number<1 || number>mus_introa || mus_introa!=32) return 0;
    S_ChangeMusic(number,1);
    return mus_playing_s_sound == &S_music[number];
}
API void warp(int e,int m){G_DeferedInitNew(sk_medium,e,m);}
API int bulk(unsigned pos,void *p,unsigned n){return fetch(pos,p,n);}
#endif



#include "music.h"
