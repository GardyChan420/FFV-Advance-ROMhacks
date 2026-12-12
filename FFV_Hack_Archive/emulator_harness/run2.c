#include <mgba/core/core.h>
#include <mgba/core/config.h>
#include <mgba/core/blip_buf.h>
#include <mgba/debugger/debugger.h>
#include <mgba-util/vfs.h>
#include <mgba/gba/interface.h>
#include <mgba/internal/arm/arm.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint32_t buf[256*160];
static struct mCore* core;
static struct mDebugger* dbg;
static FILE* logf_;
static int watching=0; static uint32_t pk_a=0,pk_r=0,pk_v=0; static int pk_on=0;
static void pentered(struct mDebuggerPlatform* pl, enum mDebuggerEntryReason r, struct mDebuggerEntryInfo* info){ struct mDebugger* d=pl->p;
  if(r==DEBUGGER_ENTER_WATCHPOINT){
    struct ARMCore* cpu=core->cpu;
    uint32_t pc=cpu->gprs[15];
    fprintf(logf_,"WP %s pc=%08x lr=%08x addr=%08x r0=%x r1=%x r2=%x\n", info->type.wp.accessType==WATCHPOINT_WRITE?"W":"R", pc-(cpu->executionMode==MODE_THUMB?4:8), cpu->gprs[14], info->address, cpu->gprs[0],cpu->gprs[1],cpu->gprs[2]);
  }
  if(r==DEBUGGER_ENTER_BREAKPOINT){ struct ARMCore* cpu=core->cpu; if(pk_on && cpu->gprs[15]-4==pk_a){ cpu->gprs[pk_r]=pk_v; } fprintf(logf_,"BP pc=%08x lr=%08x r0=%x r1=%x r2=%x r3=%x acc0=%02x%02x%02x%02x acc4=%02x%02x%02x%02x idx=%02x job=%02x\n",cpu->gprs[15]-4,cpu->gprs[14],cpu->gprs[0],cpu->gprs[1],cpu->gprs[2],cpu->gprs[3], core->busRead8(core,cpu->gprs[0]+0x2a1),core->busRead8(core,cpu->gprs[0]+0x2a2),core->busRead8(core,cpu->gprs[0]+0x2a3),core->busRead8(core,cpu->gprs[0]+0x2a4), core->busRead8(core,cpu->gprs[4]+0x2a1),core->busRead8(core,cpu->gprs[4]+0x2a2),core->busRead8(core,cpu->gprs[4]+0x2a3),core->busRead8(core,cpu->gprs[4]+0x2a4), core->busRead8(core,cpu->gprs[0]), core->busRead8(core,core->busRead32(core,cpu->gprs[0]+4)+1)); }
  d->state=DEBUGGER_RUNNING;
}

static uint32_t (*o8)(struct ARMCore*,uint32_t,int*); static uint32_t (*o16)(struct ARMCore*,uint32_t,int*); static uint32_t (*o32)(struct ARMCore*,uint32_t,int*);
static uint32_t rlo=1,rhi=0; static int rlog=0;
static void logrd(struct ARMCore*cpu,uint32_t a,int w){ if(rlog&&a+w>rlo&&a<=rhi){ fprintf(logf_,"RD%d %08x pc=%08x lr=%08x\n",w,a,cpu->gprs[15]-(cpu->executionMode==MODE_THUMB?4:8),cpu->gprs[14]); } }
static int vlog=0; static uint32_t l8(struct ARMCore*c,uint32_t a,int*cc){logrd(c,a,1);uint32_t v=o8(c,a,cc); if(vlog&&(v==0xfc||v==0x8b)&&a>=0x02000000&&a<0x08000000) fprintf(logf_,"V8 %08x=%02x pc=%08x lr=%08x\n",a,v,c->gprs[15]-4,c->gprs[14]); return v;}
static uint32_t l16(struct ARMCore*c,uint32_t a,int*cc){logrd(c,a,2);return o16(c,a,cc);}
static uint32_t l32(struct ARMCore*c,uint32_t a,int*cc){logrd(c,a,4);return o32(c,a,cc);}

static void (*s8)(struct ARMCore*,uint32_t,int8_t,int*); static void (*s16)(struct ARMCore*,uint32_t,int16_t,int*); static void (*s32)(struct ARMCore*,uint32_t,int32_t,int*);
static uint32_t wlo=1,whi=0; static int wlog=0;
static void logwr(struct ARMCore*cpu,uint32_t a,int w,uint32_t v){ if(wlog&&a+w>wlo&&a<=whi){ fprintf(logf_,"WR%d %08x=%x pc=%08x lr=%08x\n",w,a,v,cpu->gprs[15]-(cpu->executionMode==MODE_THUMB?4:8),cpu->gprs[14]); } }
static void w8f(struct ARMCore*c,uint32_t a,int8_t v,int*cc){logwr(c,a,1,(uint8_t)v);s8(c,a,v,cc);}
static void w16f(struct ARMCore*c,uint32_t a,int16_t v,int*cc){logwr(c,a,2,(uint16_t)v);s16(c,a,v,cc);}
static void w32f(struct ARMCore*c,uint32_t a,int32_t v,int*cc){logwr(c,a,4,(uint32_t)v);s32(c,a,v,cc);}
static void shot(const char*fn){
  FILE*f=fopen(fn,"wb"); fprintf(f,"P6\n240 160\n255\n");
  for(int y=0;y<160;y++)for(int x=0;x<240;x++){uint32_t c=buf[y*256+x]; fputc(c&0xff,f);fputc((c>>8)&0xff,f);fputc((c>>16)&0xff,f);} fclose(f);
}
static uint32_t rd32(uint32_t a){return core->busRead32(core,a);}
int main(int argc,char**argv){
  core=mCoreFind(argv[1]); core->init(core); mCoreInitConfig(core,NULL);
  core->setVideoBuffer(core,buf,256);
  mCoreLoadFile(core,argv[1]);
  if(strcmp(argv[2],"-")) mCoreLoadSaveFile(core,argv[2],false);
  core->reset(core);
  dbg=calloc(1,sizeof(struct mDebugger)); dbg->type=DEBUGGER_CUSTOM; mDebuggerAttach(dbg,core); dbg->platform->entered=pentered;
  logf_=fopen("out.txt","w");
  FILE*s=fopen(argv[3],"r"); char line[512]; unsigned frame=0;
  while(fgets(line,sizeof line,s)){
    char cmd[32]; unsigned a=0,b=0; char name[256]="";
    int n=sscanf(line,"%31s %x %x %255s",cmd,&a,&b,name);
    if(!strcmp(cmd,"run")){ for(unsigned i=0;i<a;i++){mDebuggerRunFrame(dbg);frame++;} }
    else if(!strcmp(cmd,"key")){ core->setKeys(core,a); for(unsigned i=0;i<b;i++){mDebuggerRunFrame(dbg);frame++;} core->setKeys(core,0);}
    else if(!strcmp(cmd,"shot")){ sscanf(line,"%*s %255s",name); shot(name); }
    else if(!strcmp(cmd,"r32")){ fprintf(logf_,"r32 %08x = %08x\n",a,rd32(a)); }
    else if(!strcmp(cmd,"pk")){ unsigned v=0; sscanf(line,"%*s %x %x %x",&pk_a,&pk_r,&v); pk_v=v; pk_on=1; }
    else if(!strcmp(cmd,"w8")){ core->busWrite8(core,a,b); }
    else if(!strcmp(cmd,"w32")){ core->busWrite32(core,a,b); }
    else if(!strcmp(cmd,"rw")){ struct ARMCore*cpu=core->cpu; if(!o8){o8=cpu->memory.load8;o16=cpu->memory.load16;o32=cpu->memory.load32;cpu->memory.load8=l8;cpu->memory.load16=l16;cpu->memory.load32=l32;} rlo=a; rhi=a+b-1; rlog=1; }
    else if(!strcmp(cmd,"vlog")){ struct ARMCore*cpu=core->cpu; if(!o8){o8=cpu->memory.load8;o16=cpu->memory.load16;o32=cpu->memory.load32;cpu->memory.load8=l8;cpu->memory.load16=l16;cpu->memory.load32=l32;} vlog=a; }
    else if(!strcmp(cmd,"rwoff")){ rlog=0; }
    else if(!strcmp(cmd,"dump")){ fprintf(logf_,"DUMP %08x:",a); for(unsigned i=0;i<b;i++) fprintf(logf_," %02x",core->busRead8(core,a+i)); fprintf(logf_,"\n"); }
    else if(!strcmp(cmd,"ww")){ struct ARMCore*cpu=core->cpu; if(!s8){s8=cpu->memory.store8;s16=cpu->memory.store16;s32=cpu->memory.store32;cpu->memory.store8=w8f;cpu->memory.store16=w16f;cpu->memory.store32=w32f;} wlo=a; whi=a+b-1; wlog=1; }
    else if(!strcmp(cmd,"bp")){ struct mBreakpoint bp={.address=a,.segment=-1,.type=BREAKPOINT_HARDWARE}; dbg->platform->setBreakpoint(dbg->platform,&bp); }
    else if(!strcmp(cmd,"watch")){ struct mWatchpoint wp={.address=a,.type=(b?b:WATCHPOINT_READ),.segment=-1}; dbg->platform->setWatchpoint(dbg->platform,&wp); }
    fflush(logf_);
  }
  return 0;
}
