"""Mechanical changes to the pinned header. Keep the upstream tree pristine."""
def adapt(h):
    # Thumb treats plain char as unsigned. Preserve negative movement in
    # DOOM's one-byte ticcmd fields, including demos and reverse motion.
    for field in ('forwardmove','sidemove'):
        decl='    char '+field+';'
        assert h.count(decl)==1
        h=h.replace(decl,'    signed char '+field+';')
    h=h.replace('MAXEVENTS (64 * 64)','MAXEVENTS 128')
    h=h.replace('MAXWIDTH 1120','MAXWIDTH 320').replace('MAXHEIGHT 832','MAXHEIGHT 200')
    # Evaluate the original integer gain expression on demand, saving 64 KiB.
    h=h.replace('int vol_lookup[128 * 256];','')
    for side in ['left','right']:
        table='channel'+side+'vol_lookup'
        h=h.replace('int* '+table,'int '+table)
        h=h.replace('&vol_lookup['+side+'vol * 256]',side+'vol')
        h=h.replace(table+'[chan][sample]', '('+table+'[chan] * ((int)sample - 128) * 256) / 127')
    i=h.index('    // Generates volume lookup tables')
    h=h[:i]+h[h.index('\n}',i):]
    start=h.index('    double c;',h.index('fixed_t FixedDiv2(fixed_t a, fixed_t b)\n{'))
    end=h.index('\n}',start)
    h=h[:start]+'''    if (!b) I_Error("FixedDiv: zero");
    long long q=((long long)a * FRACUNIT) / b;
    if(q>2147483647LL || q< -2147483648LL) I_Error("FixedDiv: overflow");
    return (fixed_t)q;'''+h[end:]
    # Share immutable effect buffers only after comparing every payload byte.
    marker='sfx = (unsigned char*)W_CacheLumpNum(sfxlump, PU_STATIC);'
    h=h.replace(marker,marker+'''
    static unsigned char *seen[NUMSFX];
    static int sizes[NUMSFX], nseen;
    for (int k=0;k<nseen;k++) {
        if(sizes[k]!=size) continue;
        int j=0;
        while(j<size && seen[k][j]==sfx[j]) ++j;
        if(j==size) {
            Z_Free(sfx);
            *len=((size-8+SAMPLECOUNT-1)/SAMPLECOUNT)*SAMPLECOUNT;
            return seen[k]+8;
        }
    }''')
    marker='paddedsfx = (unsigned char*)Z_Malloc(paddedsize + 8, PU_STATIC, 0);'
    h=h.replace(marker,marker+'''
    if(nseen<NUMSFX) { sizes[nseen]=size; seen[nseen++]=paddedsfx; }''')
    # S_Start has installed the new track before geometry and texture reads.
    start=h.index('void P_SetupLevel(int episode, int map, int playermask, skill_t skill)\n{')
    stop=h.index('\n}',start)
    loading=h[start:stop]
    assert loading.count('S_Start();')==1
    h=h[:start]+loading.replace('S_Start();','S_Start(); loading_map=1;')+'\n    loading_map=0;'+h[stop:]
    return h

