import struct
from math import sqrt
import app
from events.input import Buttons, BUTTON_TYPES
from system.eventbus import eventbus
from system.scheduler.events import RequestForegroundPushEvent

A=0x33
STATUS=0x8000
CTRL=0x800d
N=192

def W(b,n):
    n*=2
    return b[n]<<8|b[n+1]

def S(x,n=16):
    return x-(1<<n) if x>>(n-1) else x

def D(e,a,n):
    return S((W(e,a+(n>>2))>>(4*(n&3)))&15,4)

class Thermal(app.App):
    def __init__(self,config=None):
        self.i=config.i2c
        self.b=Buttons(self)
        self.e=bytearray(1664)
        self.f=bytearray(1664)
        self.h=[None,None]
        self.hot=None
        self.st=self.n=self.ms=self.retry=0
        self.fg=False
        self.dirty=True

    def reg(self,a):
        return struct.unpack(">H",self.i.readfrom_mem(A,a,2,addrsize=16))[0]

    def wr(self,a,v):
        self.i.writeto_mem(A,a,struct.pack(">H",v),addrsize=16)

    def read(self,b,a):
        n=min(N,832-self.n)
        self.i.readfrom_mem_into(A,a+self.n,memoryview(b)[self.n*2:(self.n+n)*2],addrsize=16)
        self.n+=n
        return self.n==832

    def step(self):
        if self.ms<self.retry:
            return
        if self.st==0:
            if self.read(self.e,0x2400):
                c=self.reg(CTRL)
                self.wr(CTRL,(c&~0x380)|(2<<7)|0x1000)
                self.st=1
        elif self.st==1:
            x=self.reg(STATUS)
            if x&8:
                self.sub=x&1
                self.wr(STATUS,0x30)
                self.n=0
                self.st=2
        elif self.st==2:
            if self.read(self.f,0x400):
                self.ctrl=self.reg(CTRL)
                if self.reg(STATUS)&8:self.st=1
                else:self.p=0;self.m=None;self.st=3
        else:self.calc()

    def calc(self):
        e,f,w,s=self.e,self.f,W,S
        sub=self.sub
        if any(w(f,x)==0x7fff for x in (768,776,778,800,808,810)):
            self.st=1;return
        x=w(e,51)
        kvdd=s(x>>8,8)*32
        v25=((x&255)-256)*32-8192
        er=(w(e,56)>>12)&3
        rr=(self.ctrl>>10)&3
        vdd=((1<<er)/(1<<rr)*s(w(f,810))-v25)/kvdd+3.3
        x=w(e,50)
        kvpt=s(x>>10,6)/4096
        ktpt=s(x&1023,10)/8
        pt=s(w(f,800))
        apt=(w(e,16)>>12)/4+8
        pta=pt/(pt*apt+s(w(f,768)))*(1<<18)
        ta=(pta/(1+kvpt*(vdd-3.3))-w(e,49))/ktpt+25
        dt=ta-25
        dv=vdd-3.3
        gain=s(w(e,48))/s(w(f,778))
        tgc=s(w(e,60)&255,8)/32
        ksta=s(w(e,60)>>8,8)/8192
        em=.95
        ta4=(ta+273.15)**4
        tr4=(ta-8+273.15)**4
        tatr=tr4-(tr4-ta4)/em

        x=w(e,57)
        cpa0=s(x&1023,10)/(1<<((w(e,32)>>12)+27))
        cpa1=(1+s(x>>10,6)/128)*cpa0
        x=w(e,58)
        cpo0=s(x&1023,10)
        cpo1=cpo0+s(x>>10,6)
        x=w(e,56);krs=x&15;kts=((x>>4)&15)+8;kvs=(x>>8)&15
        cpkt=s(w(e,59)&255,8)/(1<<kts)
        cpkv=s(w(e,59)>>8,8)/(1<<kvs)
        cm=not(w(e,10)&0x800)
        mode=bool(self.ctrl&0x1000)
        x=w(e,53)
        c0=s(x&63,6)/16
        c1=s((x>>6)&31,5)/2
        c2=s(x>>11,5)/8
        cp=s(w(f,776+32*sub))*gain
        cpo=cpo0 if not sub else cpo1+(c0 if mode!=cm else 0)
        cp-=cpo*(1+cpkt*dt)*(1+cpkv*dv)

        x=w(e,63)
        step=((x>>12)&3)*10
        ct2=((x>>4)&15)*step
        ct3=ct2+((x>>8)&15)*step
        z=1<<((x&15)+8)
        ks=(s(w(e,61)&255,8)/z,s(w(e,61)>>8,8)/z,
            s(w(e,62)&255,8)/z,s(w(e,62)>>8,8)/z)
        ar=(1/(1+ks[0]*40),1,1+ks[1]*ct2,
            (1+ks[1]*ct2)*(1+ks[2]*(ct3-ct2)))
        ct=(-40,0,ct2,ct3)
        oe=w(e,16)
        ae=w(e,32)
        x=w(e,54);y=w(e,55)
        kr=(s(x>>8,8),s(y>>8,8),s(x&255,8),s(y&255,8))
        x=w(e,52)
        kvr=(s(x>>12,4),s((x>>4)&15,4),s((x>>8)&15,4),s(x&15,4))
        m=self.m
        for p in range(self.p,self.p+N):
            pw=w(e,64+p)
            if pw==0 or pw&1 or w(f,p)==0x7fff:
                continue
            r=p>>5;c=p&31;rp=r&1
            if (rp^(c&1) if mode else rp)!=sub:
                continue
            off=s(w(e,17))+D(e,18,r)*(1<<((oe>>8)&15))+D(e,24,c)*(1<<((oe>>4)&15))+s(pw>>10,6)*(1<<(oe&15))
            sp=2*rp+(c&1)
            kta=(kr[sp]+s((pw>>1)&7,3)*(1<<krs))/(1<<kts)
            kv=kvr[sp]/(1<<kvs)
            ir=s(w(f,p))*gain-off*(1+kta*dt)*(1+kv*dv)
            if mode!=cm:
                ir+=c2*(2*rp-1)-c1*((p&2)-1)*(p&1)*(1-2*rp)
            ir=(ir-tgc*cp)/em
            alpha=(w(e,33)+D(e,34,r)*(1<<((ae>>8)&15))+D(e,40,c)*(1<<((ae>>4)&15))+s((pw>>4)&63,6)*(1<<(ae&15)))/(1<<((ae>>12)+30))-tgc*(cpa0+cpa1)/2
            ac=alpha*(1+ksta*dt)
            z=ac*ac*ac*(ir+ac*tatr)
            if z<=0:
                continue
            sx=sqrt(sqrt(z))*ks[1]
            z=ir/(ac*(1-ks[1]*273.15)+sx)+tatr
            if z<=0:
                continue
            to=sqrt(sqrt(z))-273.15
            q=0 if to<0 else (1 if to<ct2 else (2 if to<ct3 else 3))
            z=ir/(ac*ar[q]*(1+ks[q]*(to-ct[q])))+tatr
            if z>0:
                to=sqrt(sqrt(z))-273.15
                if m is None or to>m:
                    m=to
        self.p+=N;self.m=m
        if self.p<768:return
        self.st=1
        if m is not None:
            self.h[sub]=m
            if None not in self.h:
                self.hot=max(self.h)
                self.dirty=True

    def update(self,delta):
        if not self.fg:
            eventbus.emit(RequestForegroundPushEvent(self));self.fg=True
        if self.b.get(BUTTON_TYPES["CANCEL"]):
            self.b.clear();self.minimise()
        self.ms+=delta
        try:
            self.step()
        except OSError:
            self.st=self.n=0
            self.h=[None,None]
            self.hot=None
            self.retry=self.ms+1000
            self.dirty=True
        d=self.dirty;self.dirty=False
        return d

    def draw(self,ctx):
        ctx.rgb(0,0,0).rectangle(-120,-120,240,240).fill()
        ctx.text_align=ctx.CENTER
        if self.hot is None:
            ctx.rgb(1,.6,.1);ctx.font_size=18
            ctx.move_to(0,-10).text("Reading camera...")
        else:
            ctx.rgb(.7,.7,.7);ctx.font_size=18
            ctx.move_to(0,-50).text("HIGHEST")
            ctx.rgb(1,.35,.05);ctx.font_size=52
            ctx.move_to(0,20).text("%.1f °C"%self.hot)

__app_export__=Thermal

