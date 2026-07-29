Q=enumerate
L=None
K=len
H=max
I=min
E=False
C=1.
B=.0
import app,imu,math as J
from events.input import BUTTON_TYPES as M,Buttons as R
from system.eventbus import eventbus as S
from system.scheduler.events import RequestForegroundPushEvent as T
F=J.pi*2.
A=.8660254
G=9.
U=104.
V=U*A
W=V-G-1.5
X=.08
N=.15
Y=9.81
Z=55.
a=.9
O=26e1
b=.52
P=18.
D=(B,-104.),(90.07,-52.),(90.07,52.),(B,104.),(-90.07,52.),(-90.07,-52.)
c=(C,B),(.5,A),(-.5,A),(-C,B),(-.5,-A),(.5,-A)
class d(app.App):
	def __init__(A,config=L):super().__init__();A.config=config;A.buttons=R(A);A.foreground=E;B,C,D=imu.acc_read();A.gravity_x=C;A.gravity_y=B;A.reset_ball()
	def reset_ball(A):A.x=B;A.y=B;A.vx=B;A.vy=B;A.trail=[(B,B)];A.hit_edge=L;A.hit_x=B;A.hit_y=B;A.hit_flash=B;A.hint_ms=2200
	def _filtered_gravity(A,elapsed):
		C=elapsed;G,H,L=imu.acc_read();E=C/(X+C)if C>0 else 0;A.gravity_x+=E*(H-A.gravity_x);A.gravity_y+=E*(G-A.gravity_y);D=J.sqrt(A.gravity_x*A.gravity_x+A.gravity_y*A.gravity_y)
		if D<=N:return B,B
		K=I(D,Y)-N;F=Z*K/D;return A.gravity_x*F,A.gravity_y*F
	def _physics_step(A,gx,gy,elapsed):
		D=elapsed;A.vx+=gx*D;A.vy+=gy*D;L=C/(C+a*D);A.vx*=L;A.vy*=L;M=J.sqrt(A.vx*A.vx+A.vy*A.vy)
		if M>O:N=O/M;A.vx*=N;A.vy*=N
		A.x+=A.vx*D;A.y+=A.vy*D
		for V in range(2):
			for(T,U)in Q(c):
				E,F=U;K=A.x*E+A.y*F-W
				if K<=0:continue
				A.x-=K*E;A.y-=K*F;H=A.vx*E+A.vy*F
				if H<=0:continue
				if H<P:R=B
				else:R=-H*b;A.hit_edge=T;A.hit_x=A.x+E*(G+1.5);A.hit_y=A.y+F*(G+1.5);A.hit_flash=I(C,.25+(H-P)/15e1)
				S=R-H;A.vx+=S*E;A.vy+=S*F
	def update(A,delta):
		F=delta
		if not A.foreground:S.emit(T(A));A.foreground=True
		if A.buttons.get(M['CANCEL']):A.buttons.clear();A.minimise();return E
		if A.buttons.get(M['CONFIRM']):A.buttons.clear();A.reset_ball()
		C=I(H(F,0),100)/1e3;G,J=A._filtered_gravity(C);D=C
		while D>1e-06:L=I(D,.025);A._physics_step(G,J,L);D-=L
		N=A.vx*A.vx+A.vy*A.vy
		if G==0 and J==0 and N<4.:A.vx=A.vy=B
		if N>9.:
			A.trail.append((A.x,A.y))
			if K(A.trail)>7:A.trail.pop(0)
			A.hint_ms=0
		elif K(A.trail)>1:A.trail.pop(0)
		A.hit_flash=H(B,A.hit_flash-C*4.5);A.hint_ms=H(0,A.hint_ms-F);return True
	def _hex_path(F,ctx,scale=C):
		B=scale;A=ctx;A.begin_path();A.move_to(D[0][0]*B,D[0][1]*B)
		for(C,E)in D[1:]:A.line_to(C*B,E*B)
		A.close_path()
	def _draw_arena(B,ctx):
		A=ctx;A.rgb(.012,.025,.045).rectangle(-120,-120,240,240).fill();B._hex_path(A);A.rgb(.025,.07,.085).fill()
		for(C,D)in((.34,.08),(.67,.13)):B._hex_path(A,C);A.line_width=1;A.rgba(.18,.68,.85,D).stroke()
		B._hex_path(A);A.line_width=2.5;A.rgb(.18,.55,.68).stroke()
	def _draw_impact(A,ctx):
		B=ctx
		if A.hit_edge is L or A.hit_flash<=0:return
		G=(A.hit_edge+1)%6;H=D[G];I=D[(G+1)%6];B.line_width=9;B.rgba(C,.34,.12,.2*A.hit_flash);B.move_to(*H).line_to(*I).stroke();B.line_width=3;B.rgba(C,.82,.2,.85*A.hit_flash);B.move_to(*H).line_to(*I).stroke();J=5.+17.*(C-A.hit_flash);B.line_width=C+2.*A.hit_flash;B.rgba(C,.75,.15,A.hit_flash);B.arc(A.hit_x,A.hit_y,J,0,F,E).stroke()
	def _draw_ball(A,ctx):
		D=ctx;J=K(A.trail)
		for(L,H)in Q(A.trail):I=(L+1)/J;D.rgba(C,.48,.05,.04+.16*I);D.arc(H[0],H[1],2.+3.*I,0,F,E).fill()
		D.rgba(B,B,B,.35);D.arc(A.x+2,A.y+3,10,0,F,E).fill();D.rgba(C,.65,.04,.1);D.arc(A.x,A.y,14,0,F,E).fill();D.radial_gradient(A.x-3,A.y-4,0,A.x,A.y,G+1);D.add_stop(B,(C,C,.86),C);D.add_stop(.45,(.98,.88,B),C);D.add_stop(C,(.96,.35,.02),C);D.begin_path();D.arc(A.x,A.y,G,0,F,E).fill();D.rgb(C,C,.92);D.arc(A.x-3,A.y-3,1.8,0,F,E).fill()
	def draw(B,ctx):
		A=ctx;A.save();B._draw_arena(A)
		if B.hint_ms>0:A.font_size=11;A.text_align=A.CENTER;A.text_baseline=A.MIDDLE;A.rgba(.4,.76,.84,B.hint_ms/22e2);A.move_to(0,82).text('TILT TO ROLL')
		B._draw_impact(A);B._draw_ball(A);A.restore()
__app_export__=d