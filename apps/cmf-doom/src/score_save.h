/* Single-player v3 save format. During a menu action the two 320x200
 * screens form one 128000-byte scratch area. No new zone allocation. */
enum { ROOM=2*SCREENWIDTH*SCREENHEIGHT, NSAVE=6 };
typedef struct {unsigned magic,len,crc,tics; byte episode,map,skill,slot;} SaveHead;
static int extra,slotIndex;
static SaveHead headers[NSAVE];
static int validHead(SaveHead *s,int i){
    return s->magic==0x33505744u && s->len>sizeof(*s)+sizeof(player_t)
        && s->len<=ROOM && s->slot==i && s->episode>=1 && s->episode<=3
        && s->map>=1 && s->map<=9 && s->skill<=4;
}
static void slotMenu(int mode){
    extra=mode;
    for(int i=0;i<NSAVE;i++){
        if(io(1+i,0,0,&headers[i],sizeof(SaveHead))!=sizeof(SaveHead))headers[i].magic=0;
    }
}
static void storeGame(void){
    byte *buf=screens[0];
    SaveHead *s=(SaveHead*)buf;
    gameaction=ga_nothing;
    if(gamestate!=GS_LEVEL)return;
    // World records use 14 bytes per sector, up to 26 per line.
    if(14*numsectors+26*numlines+sizeof(player_t)+sizeof(*s)>ROOM-512)goto failed;
    doom_memset(buf,0,ROOM);
    save_p=buf+sizeof(*s);
    P_ArchivePlayers(); P_ArchiveWorld(); P_ArchiveThinkers();
    if(!save_p)goto failed;
    P_ArchiveSpecials();
    if(!save_p)goto failed;
    *save_p++=0x1d;
    *s=(SaveHead){0x33505744u,save_p-buf,0,leveltime,gameepisode,gamemap,gameskill,slotIndex};
    s->crc=check(buf+12,s->len-12);
    if(io(1+slotIndex,2,0,buf,s->len)==(int)s->len){
        players[0].message=GGSAVED;
        return;
    }
failed:
    players[0].message="SAVE FAILED";
}
static void restoreGame(void){
    int i=slotIndex;
    SaveHead *head=&headers[i];
    byte *buf=screens[0];
    gameaction=ga_nothing;
    if(!validHead(head,i)||io(1+i,0,0,buf,head->len)!=(int)head->len ||
       check(head,sizeof(SaveHead))!=check(buf,sizeof(SaveHead)) || head->crc!=check(buf+12,head->len-12)
       || buf[head->len-1]!=0x1d){
        M_StartControlPanel();extra=6;return;
    }
    G_InitNew(head->skill,head->episode,head->map);
    leveltime=head->tics;
    save_p=buf+sizeof(SaveHead);
    P_UnArchivePlayers();P_UnArchiveWorld();P_UnArchiveThinkers();P_UnArchiveSpecials();
    if(save_p!=buf+head->len-1 || *save_p!=0x1d)I_Error("Save");
    players[0].message="GAME LOADED";
}

