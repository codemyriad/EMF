b=float
U=bytearray
O=False
S=bytes
F=min
K='f'
J=1.
I=range
D=True
H=.0
B=None
from array import array as G
from math import sqrt
import app
from events.input import BUTTON_TYPES as E,Buttons as X
from system.eventbus import eventbus as Y
from system.scheduler.events import RequestForegroundPushEvent as Z
try:import micropython
except ImportError:
	class micropython:
		@staticmethod
		def native(f):return f
L=51
M=32768
N=32781
C=832
a=416
Q=.95
P=1000
def V(buf,index):A=index;A*=2;return buf[A]<<8|buf[A+1]
def W(value,bits=16):A=value;return A-(1<<bits)if A>>bits-1 else A
def R(cal,base,index):A=index;return W(V(cal,base+(A>>2))>>4*(A&3)&15,4)
@micropython.native
def T(frame,sub,p0,p1,off,kta,kv,alc,ilc,out,gain,dt,dv,tgccp,kstadt,tatr,ks4,ar4,ct4,sqrt=sqrt):
	P=frame;L=ct4;K=tatr;E=sqrt;M=1e9;F=-1e9;S=L[2];T=L[3];Q=ks4[1];U=J-Q*273.15
	for B in I(p0,p1):
		if(B>>5^B)&1!=sub:continue
		C=alc[B]
		if C==H:continue
		R=B*2;G=P[R]<<8|P[R+1]
		if G&32768:G-=65536
		if G==32767:continue
		N=G*gain-off[B]*(J+kta[B]*dt)*(J+kv[B]*dv)+ilc[B]-tgccp;C=C*kstadt;D=C*C*C*(N+C*K)
		if D<=H:continue
		D=N/(C*U+E(E(D))*Q)+K
		if D<=H:continue
		A=E(E(D))-273.15;O=0 if A<H else 1 if A<S else 2 if A<T else 3;D=N/(C*ar4[O]*(J+ks4[O]*(A-L[O])))+K
		if D<=H:continue
		A=E(E(D))-273.15;out[B]=A
		if A<M:M=A
		if A>F:F=A
	if F<-1e8:return
	return M,F
@micropython.native
def c(to,buf,lo,k,int=int):
	B=buf;A=0;F=0
	for G in I(24):
		D=-1;E=0
		for H in I(32):
			C=int((to[F]-lo)*k)
			if C<0:C=0
			elif C>31:C=31
			if C!=D:
				if D>=0:B[A]=G<<5|E;B[A+1]=H-E;B[A+2]=D;A+=3
				E=H;D=C
			F+=1
		B[A]=G<<5|E;B[A+1]=32-E;B[A+2]=D;A+=3
	return A
def d():
	B=(0,0,0),(32,0,64),(128,0,128),(208,40,16),(255,120,0),(255,208,40),(255,255,255);C=[]
	for E in I(32):D=E*6/31;A=F(int(D),5);G=D-A;C.append(tuple((B[A][C]+(B[A+1][C]-B[A][C])*G)/255 for C in I(3)))
	return C
class A(app.App):
	def __init__(A,config=B):E=config;A.i=E.i2c if E else B;A.b=X(A);A.cal=U(C*2);A.f=U(C*2);A.to_=G(K,S(3072));A.rbuf=G('H',S(4608));A.pal=d();A.mm=[B,B];A.hot=B;A.cold=B;A.vl=A.vh=B;A.md=0;A.st=0;A.nw=0;A.ms=0;A.rt=0;A.fg=O;A.dy=D;A.dn=O
	def rr(B,addr):A=B.i.readfrom_mem(L,addr,2,addrsize=16);return A[0]<<8|A[1]
	def wr(B,addr,value):A=value;B.i.writeto_mem(L,addr,S((A>>8,A&255)),addrsize=16)
	def rb(A,buf,base):B=F(a,C-A.nw);A.i.readfrom_mem_into(L,base+A.nw,memoryview(buf)[A.nw*2:(A.nw+B)*2],addrsize=16);A.nw+=B;return A.nw==C
	def decode(F):
		A,D,C=F.cal,V,W;B=D(A,51);t=C(B>>8,8)*32;u=((B&255)-256)*32-8192;v=D(A,56)>>12&3;B=D(A,50);w=C(B>>10,6)/4096;x=C(B&1023,10)/8;y=(D(A,16)>>12)/4+8;z=D(A,49);A0=C(D(A,48));c=C(D(A,60)&255,8)/32;A1=C(D(A,60)>>8,8)/8192;B=D(A,57);d=C(B&1023,10)/(1<<(D(A,32)>>12)+27);A2=(1+C(B>>10,6)/128)*d;B=D(A,58);e=C(B&1023,10);A3=e+C(B>>10,6);B=D(A,56);A4=B&15;f=(B>>4&15)+8;L=B>>8&15;A5=C(D(A,59)&255,8)/(1<<f);A6=C(D(A,59)>>8,8)/(1<<L);g=not D(A,10)&2048;h=H;B=D(A,53);A7=C(B&63,6)/16;A8=C(B>>6&31,5)/2;A9=C(B>>11,5)/8
		if not g:h=A7
		B=D(A,63);i=(B>>12&3)*10;M=(B>>4&15)*i;j=M+(B>>8&15)*i;T=1<<(B&15)+8;N=C(D(A,61)&255,8)/T,C(D(A,61)>>8,8)/T,C(D(A,62)&255,8)/T,C(D(A,62)>>8,8)/T;AA=1/(1+N[0]*40),J,1+N[1]*M,(1+N[1]*M)*(1+N[2]*(j-M));AB=-4e1,H,b(M),b(j);F.sc=v,t,u,y,w,z,x,A0,e,A3,h,A5,A6,c,A1,N,AA,AB;X=D(A,16);U=D(A,32);B=D(A,54);k=D(A,55);AC=C(B>>8,8),C(k>>8,8),C(B&255,8),C(k&255,8);B=D(A,52);AD=C(B>>12,4)/(1<<L),C(B>>4&15,4)/(1<<L),C(B>>8&15,4)/(1<<L),C(B&15,4)/(1<<L);AE=C(D(A,17));AF=D(A,33);AG=c*(d+A2)/2;l=J/Q;O=S(3072);m=G(K,O);n=G(K,O);o=G(K,O);p=G(K,O);q=G(K,O);r=[]
		for E in I(768):
			P=D(A,64+E)
			if P==0 or P&1:r.append(E);continue
			Y=E>>5;Z=E&31;a=Y&1;m[E]=(AE+R(A,18,Y)*(1<<(X>>8&15))+R(A,24,Z)*(1<<(X>>4&15))+C(P>>10,6)*(1<<(X&15)))*l;s=2*a+(Z&1);n[E]=(AC[s]+C(P>>1&7,3)*(1<<A4))/(1<<f);o[E]=AD[s];p[E]=(AF+R(A,34,Y)*(1<<(U>>8&15))+R(A,40,Z)*(1<<(U>>4&15))+C(P>>4&63,6)*(1<<(U&15)))/(1<<(U>>12)+30)-AG
			if not g:q[E]=(A9*(2*a-1)-A8*((E&2)-1)*(E&1)*(1-2*a))*l
		F.off,F.kta,F.kv,F.alc,F.ilc=m,n,o,p,q;F.dd=r
	def step(A):
		if A.ms<A.rt:return
		if A.i is B:A.rt=A.ms+P;return
		if A.st==0:
			if A.rb(A.cal,9216):A.st=5
		elif A.st==5:A.decode();D=A.rr(N);A.wr(N,D&~896|384|4096);A.st=1
		elif A.st==1:
			C=A.rr(M)
			if C&8:A.sp=C&1;A.wr(M,48);A.nw=0;A.st=2;return A.step()
		elif A.st==2:
			if A.rb(A.f,1024):
				A.cr=A.rr(N)
				if A.rr(M)&8:A.st=1
				else:A.st=3
		elif A.st==3:A.integrate()
		else:A.finish()
	def integrate(A):
		B,C,D=A.f,V,W;E=A.sp
		if any(C(B,A)==32767 for A in(768,776,778,800,808,810)):A.st=1;return
		N,O,P,R,S,U,X,Y,Z,a,b,c,d,e,f,g,h,i=A.sc;j=A.cr>>10&3;H=((1<<N)/(1<<j)*D(C(B,810))-P)/O+3.3;I=D(C(B,800));k=I/(I*R+D(C(B,768)))*(1<<18);F=(k/(1+S*(H-3.3))-U)/X+25;G=F-25;J=H-3.3;K=Y/D(C(B,778));L=D(C(B,776+32*E))*K;l=Z if E==0 else a+b;L-=l*(1+c*G)*(1+d*J);m=(F+273.15)**4;M=(F-8+273.15)**4;n=M-(M-m)/Q;A.pa=K/Q,G,J,e*L/Q,1+f*G,n,g,h,i;A.ph=T(A.f,E,0,384,A.off,A.kta,A.kv,A.alc,A.ilc,A.to_,*A.pa);A.st=4
	def finish(A):
		G=A.sp;A.st=1;C=T(A.f,G,384,768,A.off,A.kta,A.kv,A.alc,A.ilc,A.to_,*A.pa);E=A.ph
		if E is not B and C is not B:C=F(E[0],C[0]),max(E[1],C[1])
		else:C=C or E
		if C is B:return
		A.mm[G]=C;H=A.mm[1-G]
		if H is not B:A.cold=F(C[0],H[0]);A.hot=max(C[1],H[1]);A.dy=D
	def update(A,delta):
		if not A.fg:Y.emit(Z(A));A.fg=D
		C=A.b
		if C.get(E['CANCEL']):C.clear();A.minimise()
		elif C.get(E['CONFIRM'])or C.get(E['DOWN']):C.clear();A.md=(A.md+1)%3;A.dy=D
		elif C.get(E['UP']):C.clear();A.md=(A.md-1)%3;A.dy=D
		A.ms+=delta
		try:A.step()
		except(OSError,ZeroDivisionError):A.st=0;A.nw=0;A.mm=[B,B];A.hot=A.cold=B;A.vl=A.vh=B;A.rt=A.ms+P;A.dy=D
		F=A.dy;A.dy=O;return F or not A.dn
	def draw(C,ctx):
		A=ctx;C.dn=D;A.rgb(0,0,0).rectangle(-120,-120,240,240).fill();A.text_align=A.CENTER
		if C.hot is B:A.rgb(1,.6,.1);A.font_size=18;A.move_to(0,-10).text('Reading camera...');return
		if C.md==0:C.vid(A)
		else:E=C.md==1;A.rgb(.7,.7,.7);A.font_size=18;A.move_to(0,-50).text('HIGHEST'if E else'LOWEST');A.rgb(1,.35,.05)if E else A.rgb(.3,.6,1);A.font_size=52;A.move_to(0,20).text('%.1f °C'%(C.hot if E else C.cold))
	def vid(A,ctx):
		L='%.1f';C=ctx
		for F in A.dd:A.to_[F]=A.to_[F-1 if F&31 else F+1]
		if A.vl is B:A.vl,A.vh=A.cold,A.hot
		else:A.vl+=.25*(A.cold-A.vl);A.vh+=.25*(A.hot-A.vh)
		D,G=A.vl,A.vh
		if G-D<4.:J=(G+D)/2;D,G=J-2.,J+2.
		M=c(A.to_,A.rbuf,D,31./(G-D));H=A.rbuf;N=A.pal;E=0
		while E<M:K=H[E];I=N[H[E+2]];C.rgb(I[0],I[1],I[2]).rectangle((K&31)*10-160,(K>>5)*10-120,H[E+1]*10,10).fill();E+=3
		C.font_size=16;C.rgb(1,1,1);C.move_to(0,-96).text(L%A.hot);C.move_to(0,104).text(L%A.cold)
__app_export__=A