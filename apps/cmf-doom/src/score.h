/* Play the supplied MUS events at 140 Hz, mix at 16 kHz. No I/O inside
 * the audio driver. Synth tables are part of the offline v3 data file. */
#include "tones.h"
enum { POLY=12 };
typedef struct {
    unsigned phase,step;
    int channel,key,id,velocity,env,release;
} Part;
static Part parts[POLY];
static byte instrument[16],velocity[16],ccvol[16];
static int bend[16],delaySamples,tempoFrac,scoreID;
static const byte *song,*cursor,*endScore;
static int scoregain=8,fxgain=12;
static void restartScore(void){
    cursor=song; delaySamples=0;
    doom_memset(parts,0,sizeof parts);
    for(int j=0;j<16;j++){
        instrument[j]=0; velocity[j]=90; ccvol[j]=100; bend[j]=0;
    }
}
static void playScore(int id){
    if(id==scoreID)return;
    const byte *next=(id>0 && id<=32)?W_CacheLumpNum(musLump[id],PU_STATIC):0;
    if(song){
        const byte *base=song-musOff[scoreID];
        song=0;
        Z_ChangeTag((void*)base,PU_CACHE);
    }
    scoreID=id;
    if(id<=0||id>32)return;
    const byte *base=next;
    song=base+musOff[id];
    endScore=base+musEnd[id];
    tempoFrac=0;
    restartScore();
}
static void beginNote(int ch,int key){
    Part *p=parts;
    for(Part *v=parts;v<parts+POLY;v++){
        if(!v->step){p=v;break;}
        if(v->release>p->release || (v->release==p->release && v->env*v->velocity<p->env*p->velocity))p=v;
    }
    int id=instrument[ch];
    if(ch==15) id=128+drumMap[key];
    *p=(Part){0,ch==15?65536:phaseInc[key],ch,key,id,velocity[ch],0,0};
}
static void advanceScore(void){
    for(int count=0;!delaySamples && count<256;count++){
        if(cursor>=endScore){restartScore();continue;}
        unsigned e=*cursor++,ch=e&15,op=(e>>4)&7;
        if(op==6){restartScore();continue;}
        if(cursor>=endScore){restartScore();continue;}
        unsigned k=*cursor++;
        if(op==1){
            if((k&128)&&cursor<endScore)velocity[ch]=*cursor++&127;
            beginNote(ch,k&127);
        }else if(op==0||op==3){
            for(int i=0;i<POLY;i++)if(parts[i].channel==(int)ch &&
                (op==0?parts[i].key==(int)k:(k==10||k==11)))parts[i].release=1;
        }else if(op==2)bend[ch]=(int)k-128;
        else if(op==4 && cursor<endScore){
            int val=*cursor++&127;
            if(k==0)instrument[ch]=val;
            if(k==3)ccvol[ch]=val;
        }
        if(e&128){
            unsigned d=0;
            do {
                if(cursor>=endScore){restartScore();return;}
                k=*cursor++;d=(d<<7)|(k&127);
            }while(k&128);
            tempoFrac+=d*800;
            delaySamples=tempoFrac/7;tempoFrac%=7;
        }
    }
}
static int scoreSample(void){
    if(!song)return 0;
    if(!delaySamples)advanceScore();
    if(delaySamples)delaySamples--;
    int sum=0;
    for(Part *v=parts;v<parts+POLY;v++){
        if(!v->step)continue;
        int drum=v->id>=128, ch=v->channel;
        unsigned j=v->phase>>16;
        int s;
        if(drum){
            if(j>=2048){v->step=0;continue;}
            s=drums[v->id-128][j];
            v->phase+=65536;
        }else{
            const volatile signed char *w=waves[v->id];
            int a=w[j&127], b=w[(j+1)&127];
            s=a+(((b-a)*(int)((v->phase>>8)&255))>>8);
            v->phase+=v->step+((int)(v->step>>10)*bend[ch]);
        }
        if(v->release&&!drum){
            v->env-=6;
            if(v->env<=0){v->step=0;continue;}
        }else if(v->env<1024)v->env+=drum?256:16;
        int level=(v->velocity*ccvol[ch]*v->env)>>13;
        sum+=s*level;
    }
    return (sum>>9)*scoregain;
}

