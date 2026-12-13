"""Version 3 uses private data tables alongside the existing forty archive files."""
from assets import OUT,Reader,verify,SIZE
from pathlib import Path
import re,math

def adapt(h,c,L):
    def body(name,code):
        nonlocal h
        m=re.search(r'(?m)^\w+\s+'+name+r'\([^;\n]*\)\s*\n\{',h)
        assert m,name
        h=h[:m.end()]+'\n'+code+h[h.index('\n}',m.end()):]
    body('G_BuildTiccmd','''
    doom_memset(cmd,0,sizeof(*cmd));
    if(menuactive || gamestate==GS_DEMOSCREEN)return;
    int turn=gamekeydown[key_left]-gamekeydown[key_right];
    turnheld=turn?turnheld+1:0;
    cmd->angleturn=turn*angleturn[turnheld<SLOWTURNTICS?2:0];
    cmd->forwardmove=forwardmove[0]*(gamekeydown[key_up]-gamekeydown[key_down]);
    cmd->sidemove=sidemove[0]*(gamekeydown[key_straferight]-gamekeydown[key_strafeleft]);
    if(gamekeydown[key_fire])cmd->buttons|=BT_ATTACK;
    if(gamekeydown[key_use])cmd->buttons|=BT_USE;
    for(int i=0;i<7;i++)if(gamekeydown['1'+i])cmd->buttons|=BT_CHANGE|(i<<BT_WEAPONSHIFT);
    ''')
    h=h.replace('G_InitNew(sk_medium,1,1); I_InitGraphics();','gamestate=GS_DEMOSCREEN; gameaction=ga_nothing; S_StartMusic(mus_intro); I_InitGraphics();')
    h=h.replace('S_UpdateSounds(players[0].mo); D_Display();','if(gamestate==GS_LEVEL) S_UpdateSounds(players[0].mo); D_Display();')
    h=h.replace('if(gamestate==GS_INTERMISSION) WI_Drawer(); else F_Drawer();','''if(gamestate==GS_DEMOSCREEN) V_DrawPatch(0,0,0,W_CacheLumpName("TITLEPIC",PU_CACHE));
        else if(gamestate==GS_INTERMISSION) WI_Drawer(); else F_Drawer();''')
    h=h.replace('if(gameaction==ga_newgame) G_DoNewGame();','''if(gameaction==ga_newgame) G_DoNewGame();
    else if(gameaction==ga_loadgame) G_DoLoadGame();
    else if(gameaction==ga_savegame) G_DoSaveGame();
    else if(gamestate==GS_DEMOSCREEN) return;''')
    # Restrict input to the watch controls, keeping episode and skill definitions.
    start=h.index('menuitem_t MainMenu[]')
    h=h[:start]+'''menuitem_t MainMenu[] = {
        {1,"M_NGAME",0,0},{1,"M_OPTION",0,0},{1,"M_LOADG",0,0},
        {1,"M_SAVEG",0,0},{1,"M_RDTHIS",0,0},{1,"M_QUITG",0,0}
    };
    '''+h[h.index('menu_t  MainDef',start):]
    body('M_StartControlPanel','menuactive=1; M_SetupNextMenu(&MainDef);')
    body('M_Responder',r'''
    if(ev->type!=ev_keydown) return false;
    int k=ev->data1;
    if(!menuactive) {
        if(k!=27) return false;
        if(gamestate!=GS_INTERMISSION) M_StartControlPanel();
        return true;
    }
    if(k==27){
        if(extra==1||extra==2){
            byte prefs[2]={fxgain,scoregain};
            io(7,2,0,prefs,2);
        }
        if(extra)extra=0;
        else if(currentMenu==&MainDef)M_ClearMenus();
        else M_SetupNextMenu(currentMenu==&NewDef?&EpiDef:&MainDef);
    }else if(extra>=3){
        if(extra==3 && k==13) extra=4;
        else extra=0;
    }else if(extra){
        if(k==KEY_UPARROW||k==KEY_DOWNARROW)extra=3-extra;
        else {
            int *volume=extra==1?&fxgain:&scoregain;
            if(k==KEY_LEFTARROW){if(*volume>0)--*volume;}
            else if(*volume<15)++*volume;
        }
    }else if(k==KEY_UPARROW||k==KEY_DOWNARROW){
        int n=currentMenu->numitems;
        itemOn=(itemOn+(k==KEY_UPARROW?n-1:1))%n;
    }else if(k==13){
        currentMenu->lastOn=itemOn;
        if(currentMenu!=&MainDef) currentMenu->menuitems[itemOn].routine(itemOn);
        else switch(itemOn){
            case 0:M_SetupNextMenu(&EpiDef);break;
            case 1:extra=1;break;
            case 2: M_ClearMenus();gameaction=ga_loadgame;break;
            case 3: if(gamestate==GS_LEVEL){M_ClearMenus();gameaction=ga_savegame;}else extra=5;break;
            case 4:extra=3;break;
            case 5:doom_exit(0);break;
        }
    }
    return true;''')
    i=h.index('doom_boolean M_Responder(event_t* ev)\n{')
    h=h[:i]+'static int extra,fxgain=12,scoregain=8;\n'+h[i:]
    h=h.replace('    currentMenu->routine();','''    if(extra>=3){
        if(extra<=4) V_DrawPatch(0,0,0,W_CacheLumpName(extra==3?"HELP1":"HELP2",PU_CACHE));
        else M_WriteText(70,90,extra==5?"START A GAME FIRST":"NO VALID SAVE");
        return;
    }
    if(extra){
        V_DrawPatchDirect(90,12,0,W_CacheLumpName("M_OPTTTL",PU_CACHE));
        V_DrawPatchDirect(92,56,0,W_CacheLumpName("M_SFXVOL",PU_CACHE));
        V_DrawPatchDirect(92,112,0,W_CacheLumpName("M_MUSVOL",PU_CACHE));
        M_DrawThermo(92,74,16,fxgain); M_DrawThermo(92,130,16,scoregain);
        V_DrawPatchDirect(58,51+(extra-1)*56,0,W_CacheLumpName(skullName[whichSkull],PU_CACHE));
        return;
    }
    currentMenu->routine();''')
    # All game errors exit through the port. Avoid constructing diagnostic strings on device.
    h=re.sub(r'(?m)^([ \t]*)doom_(?:strcpy|concat)\(error_buf,.*?\);[ \t]*$',r'\1(void)0;',h)
    h=h.replace('static const int pitch[256]','static volatile int pitch[256]')
    # Use one cache strategy at every memory size.
    h=h.replace('if(zone_budget<2500000)','if(1)')
    body('G_DoSaveGame','storeGame();')
    body('G_DoLoadGame','restoreGame();')
    i=h.index('void G_DoLoadGame(void)\n{')
    h=h[:i]+'#include "score_save.h"\n'+h[i:]
    for name in ('P_ArchiveThinkers','P_ArchiveSpecials'):
        i=h.index('void '+name+'(void)\n{')
        j=h.index('\n    {',h.index('for (th = thinkercap.next;',i))+6
        h=h[:j]+'\n        if(save_p>screens[0]+127488){save_p=0;return;}\n'+h[j:]
    h=h.replace('else if(gameaction==ga_loadgame) G_DoLoadGame();','else if(gameaction==ga_loadgame){G_DoLoadGame();if(gamestate==GS_DEMOSCREEN)return;}')
    h=h.replace('case 2: M_ClearMenus();gameaction=ga_loadgame;break;', 'case 2:slotMenu(7);break;')
    h=h.replace('if(gamestate==GS_LEVEL){M_ClearMenus();gameaction=ga_savegame;}', 'if(gamestate==GS_LEVEL){slotMenu(8);}')
    h=h.replace('    }else if(extra>=3){','''
    }else if(extra==7||extra==8){
        if(k==KEY_UPARROW||k==KEY_DOWNARROW)slotIndex=(slotIndex+(k==KEY_UPARROW?5:1))%6;
        else if(k==13){
            if(extra==7 && !validHead(&headers[slotIndex],slotIndex))extra=6;
            else {
                gameaction=extra==7?ga_loadgame:ga_savegame;
                extra=0;M_ClearMenus();
            }
        }
    }else if(extra>=3){''')
    h=h.replace('    if(!menuactive)return;\n    if(extra>=3){','''    if(!menuactive)return;
    for(int i=0;i<64000;i++)screens[0][i]=colormaps[20*256+screens[0][i]];
#include "score_slots.h"
    if(extra>=3){''')
    c=c.replace('case 3:return menuactive;', 'case 3:return menuactive; case 14:return extra==1||extra==2;')
    # Warm title art before opening the audio device.
    h=h.replace('S_StartMusic(mus_intro); I_InitGraphics();','S_StartMusic(mus_intro); W_CacheLumpName("TITLEPIC",PU_CACHE); I_InitGraphics();')
    # Keep playing the previous score through NAND reads.
    # Stop positional audio before freeing world objects. Queue the map
    # score only after geometry and pre-cache reads have finished.
    h=h.replace('    S_ChangeMusic(mnum, true);','    (void)mnum;')
    h=h.replace('    loading_map=0;', '    S_ChangeMusic(mus_e1m1+(gameepisode-1)*9+gamemap-1,true); loading_map=0;')
    h=h.replace('mobj->target = 0;', 'mobj->target = 0; mobj->tracer=0;')
    h=h.replace('gamestate=GS_DEMOSCREEN; gameaction=ga_nothing;', '''byte prefs[2];
    if(io(7,0,0,prefs,2)==2 && prefs[0]<16 && prefs[1]<16){fxgain=prefs[0];scoregain=prefs[1];}
    gamestate=GS_DEMOSCREEN; gameaction=ga_nothing;''')
    instruments(L)
    h=h.replace('static int extra,fxgain=12,scoregain=8;', '')
    h=h.replace('void S_ChangeMusic(int musicnum, int looping)\n{','void S_ChangeMusic(int musicnum, int looping)\n{\n    playScore(musicnum);')
    h=h.replace('void S_StopMusic(void)\n{','void S_StopMusic(void)\n{\n    playScore(0);')
    i=h.index('void D_Display(void)\n{')
    h=h[:i]+'#include "score.h"\n'+h[i:]
    c=c.replace('*p++=(s[2*k]+s[2*k+1])/2;',"""
        int v=((s[2*k]+s[2*k+1])*fxgain)/24+scoreSample();
        *p++=v>32767?32767:v< -32768?-32768:v;""")
    return h,c

def adapter(rs):
    rs=rs.replace('"tables"','"v4tbl"').replace('"ready"','"v4ok"').replace('"Loading Hangar"','"Loading DOOM"')
    rs=rs.replace('} else if x < 110 {','} else if unsafe {query(14)!=0} {if x<233 {172}else{174}} else if x < 110 {')
    rs=rs.replace('a.audio_queued() < 3072','a.audio_queued() < 5120')
    rs=rs.replace('    if id!=0',Path('src/score_io.rs').read_text()+'    if id!=0')
    # The firmware processes 2 KiB per file service. Feed the mixer before
    # each read, including menu and texture misses, not just during map load.
    rs=rs.replace('let len=data.len().min(131072-pos);','let len=data.len().min(131072-pos).min(2048); refill();')
    rs=rs.replace('        if SENT == 1024 && a.audio_queued() < 5120 {','''        for _ in 0..6 {
        if SENT == 1024 && a.audio_queued() < 5120 {''')
    rs=rs.replace('        count(8, a.now()', '''        else {break;}
        if !AUDIO || SENT!=1024 {break;}
        }
        count(8, a.now()''')
    return rs


def instruments(L):
    """Generate small periodic timbres from the IWAD's instrument operators."""
    import struct,random
    with Reader() as r:data=r.read(0,SIZE)
    rows=verify(data)
    lumps={n.rstrip(b'\0').decode('ascii','ignore'):i for i,(x,l,n) in enumerate(rows)}
    ids=['D_E%dM%d'%(e,m) for e in (1,2,3) for m in range(1,10)]+['D_INTER','D_INTRO','D_BUNNY','D_VICTOR','D_INTROA']
    offsets,ends=[0],[0]
    for name in ids:
        x,n,_=rows[lumps[name]]
        assert data[x:x+4]==b'MUS\x1a'
        size,offset=struct.unpack_from('<HH',data,x+4)
        assert 16<=offset and offset+size<=n
        offsets.append(offset);ends.append(offset+size)
    p=rows[lumps['GENMIDI']][0]+8
    def array(ctype,name,values):
        return 'static volatile '+ctype+' '+name+'={'+','.join(str(x) for x in values)+'};\n'
    txt=array('unsigned short','musLump[]',[0]+[lumps[s] for s in ids])
    txt+=array('unsigned short','musOff[]',offsets)+array('unsigned short','musEnd[]',ends)
    txt+=array('unsigned','phaseInc[]',[round(65536*128*440/16000*2**((i-69)/12)) for i in range(128)])
    waves=[]
    for i in range(128):
        patch=data[p+36*i+4:p+36*i+20]
        ratio=max(1,min(7,round(max(.5,patch[0]&15)/max(1,patch[7]&15))))
        amount=3.2*2**(-(patch[5]&63)/10)
        def timbre(t):
            m=math.sin(t*ratio)
            tone=math.sin(t+amount*m)
            if patch[6]&1:tone=.72*math.sin(t)+.28*m
            if 24<=i<32:tone=math.tanh(2.6*(tone+.16*math.sin(3*t)))
            return tone
        waves.extend(round(95*timbre(j*math.tau/128)) for j in range(128))
    txt+=array('signed char','waves[128][128]',waves)
    def percussion(k):
        if k in (35,36):return 0
        if k in (37,38,39,40):return 1
        if k in (42,44):return 2
        if k in (46,49,51,52,53,55,57,59):return 3
        return 4+(k%4)
    txt+=array('unsigned char','drumMap[]',[percussion(j) for j in range(128)])
    rng=random.Random(137)
    drum=[]
    for i in range(8):
        phase=prev=0
        for j in range(2048):
            t=j/16000
            f=[57+130*math.exp(-t*65),181,6100,4920,108,144,224,338][i]
            phase+=math.tau*f/16000
            white=rng.uniform(-1,1)
            s=math.sin(phase)*.9+.1*white
            if i==1:s=.68*white+.32*math.sin(phase)
            if i in (2,3):s=(white-prev)*.46
            prev=white
            drum.append(round(122*s*math.exp(-t*[23,26,62,16,25,25,34,35][i])*min(1,(2048-j)/100)))
    txt+=array('signed char','drums[8][2048]',drum)
    (L/'tones.h').write_text(txt)

