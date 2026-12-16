    if(extra==7||extra==8){
        V_DrawPatchDirect(72,14,0,W_CacheLumpName(extra==7?"M_LGTTL":"M_SGTTL",PU_CACHE));
        for(int i=0;i<NSAVE;i++){
            int y=52+i*22;
            M_DrawSaveLoadBorder(80,y);
            char label[]="1   E1M1   SKILL 1";
            SaveHead *s=&headers[i];
            label[0]+=i;
            if(validHead(s,i)){
                label[5]='0'+s->episode;
                label[7]='0'+s->map;
                label[17]='1'+s->skill;
            }else doom_strcpy(label+4,"EMPTY");
            M_WriteText(80,y,label);
        }
        V_DrawPatchDirect(43,47+slotIndex*22,0,W_CacheLumpName(skullName[whichSkull],PU_CACHE));
        return;
    }

