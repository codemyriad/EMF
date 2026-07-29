V='UPPER'
U='LOWER'
T=range
P=True
O='LEFT'
A='RIGHT'
N=int
M=max
L=min
J='tilt'
H='edge'
D='flat'
F=False
E=1.
C=None
import app,imu as K,math as B
from events.input import BUTTON_TYPES as Q,Buttons as W
from system.eventbus import eventbus as X
from system.scheduler.events import RequestForegroundPushEvent as Y
G=B.pi*2.
Z=.18
R=.12
a=220
b=180
S=.35
I=(.0,-108.),(93.5,-54.),(93.5,54.),(.0,108.),(-93.5,54.),(-93.5,-54.)
c=(A,''),(U,A),(U,O),(O,''),(V,O),(V,A)
d=2,3,4,5,6,1
def e(old,new,alpha):return tuple(old[A]+alpha*(new[A]-old[A])for A in T(3))
class f(app.App):
	def __init__(A,config=C):super().__init__();A.config=config;A.buttons=W(A);A.foreground=F;A.acc=K.acc_read();A.pose=J;A.pose_candidate=A.pose;A.pose_ms=0;A.edge=C;A.edge_candidate=C;A.edge_ms=0;A.tilt=45.;A.moving=F;A.compass_x=C;A.compass_y=C;A.reset_calibration()
	def reset_calibration(A):A.min_x=A.max_x=C;A.min_y=A.max_y=C;A.calibrated=F;A.compass_x=A.compass_y=C
	def _settle_pose(A,wanted,delta):
		B=wanted
		if B==A.pose:A.pose_candidate=B;A.pose_ms=0
		elif B!=A.pose_candidate:A.pose_candidate=B;A.pose_ms=0
		else:
			A.pose_ms+=delta
			if A.pose_ms>=a:A.pose=B;A.pose_ms=0
	def _settle_edge(A,wanted,delta):
		B=wanted
		if A.edge is C:A.edge=B
		elif B==A.edge:A.edge_candidate=B;A.edge_ms=0
		elif B!=A.edge_candidate:A.edge_candidate=B;A.edge_ms=0
		else:
			A.edge_ms+=delta
			if A.edge_ms>=b:A.edge=B;A.edge_ms=0
	def _update_calibration(A,mx,my):
		D=my;B=mx
		if A.min_x is C:A.min_x=A.max_x=B;A.min_y=A.max_y=D
		else:A.min_x=L(A.min_x,B);A.max_x=M(A.max_x,B);A.min_y=L(A.min_y,D);A.max_y=M(A.max_y,D)
		E=A.max_x-A.min_x;F=A.max_y-A.min_y
		if E>=S and F>=S:A.calibrated=P
		if A.calibrated:B=(B-(A.min_x+A.max_x)*.5)/(E*.5);D=(D-(A.min_y+A.max_y)*.5)/(F*.5)
		return B,D
	def _update_compass(A):
		try:B,D,E=K.mag_read()
		except Exception:return
		if B*B+D*D<1e-06:return
		B,D=A._update_calibration(B,D)
		if A.compass_x is C:A.compass_x,A.compass_y=B,D
		else:A.compass_x+=R*(B-A.compass_x);A.compass_y+=R*(D-A.compass_y)
	def update(A,delta):
		C=delta
		if not A.foreground:X.emit(Y(A));A.foreground=P
		if A.buttons.get(Q['CANCEL']):A.buttons.clear();A.minimise();return F
		if A.buttons.get(Q['CONFIRM']):A.buttons.clear();A.reset_calibration()
		C=L(M(C,0),100);R=K.acc_read();A.acc=e(A.acc,R,Z);E,I,W=A.acc;S,T,U=R;a=B.sqrt(E*E+I*I);V=B.sqrt(S*S+T*T+U*U);A.tilt=B.atan2(a,abs(W))*18e1/B.pi;A.moving=V<6. or V>14.
		if A.pose==D:O=D if A.tilt<28 else H if A.tilt>70 else J
		elif A.pose==H:O=H if A.tilt>60 else D if A.tilt<20 else J
		else:O=D if A.tilt<20 else H if A.tilt>70 else J
		if A.moving:A.pose_ms=A.edge_ms=0
		else:
			A._settle_pose(O,C)
			if A.tilt>50:b=(B.atan2(E,I)+G)%G;A._settle_edge(N((b+B.pi/6)/(B.pi/3))%6,C)
		if A.tilt<30 and not A.moving:A._update_compass()
		return P
	def _hex_path(C,ctx):
		A=ctx;A.begin_path();A.move_to(*I[0])
		for B in I[1:]:A.line_to(*B)
		A.close_path()
	def _draw_frame(B,ctx):A=ctx;A.rgb(.015,.025,.055).rectangle(-120,-120,240,240).fill();B._hex_path(A);A.line_width=2;A.rgb(.1,.25,.32).stroke()
	def _draw_compass(D,ctx):
		A=ctx;A.line_width=2;A.rgb(.16,.43,.5).arc(0,0,92,0,G,F).stroke()
		for K in T(12):J=K*G/12-B.pi/2;M=82 if K%3==0 else 87;A.line_width=3 if K%3==0 else 1;A.rgb(.55,.82,.84);A.move_to(B.cos(J)*M,B.sin(J)*M);A.line_to(B.cos(J)*91,B.sin(J)*91).stroke()
		A.text_align=A.CENTER;A.text_baseline=A.MIDDLE;A.font_size=15
		for(O,V,W)in(('N',0,-72),('E',72,0),('S',0,72),('W',-72,0)):A.rgb(E,.36,.28)if O=='N'else A.rgb(.58,.72,.76);A.move_to(V,W).text(O)
		L=0 if D.compass_x is C else B.sqrt(D.compass_x*D.compass_x+D.compass_y*D.compass_y)
		if L<1e-06:A.font_size=18;A.rgb(E,.55,.25).move_to(0,0).text('NO MAG DATA');return
		H=-D.compass_y/L;I=-D.compass_x/L;A.line_width=5;A.rgb(.18,.65,.72).move_to(-H*31,-I*31).line_to(0,0).stroke();A.rgb(E,.25,.2).move_to(0,0).line_to(H*53,I*53).stroke();P,Q=H*39,I*39;R,S=-I*8,H*8;A.begin_path();A.move_to(H*59,I*59).line_to(P+R,Q+S).line_to(P-R,Q-S).close_path();A.rgb(E,.25,.2).fill();A.rgb(.93,.98,.96).arc(0,0,5,0,G,F).fill();X=B.atan2(D.compass_y,D.compass_x)*18e1/B.pi%360;A.font_size=18;A.rgb(.88,.98,.94).move_to(0,101).text('%03d deg'%(N(X+.5)%360));A.font_size=10
		if D.calibrated:U='MAGNETIC NORTH  |  OK: RECAL'
		else:U='ROTATE FLAT TO CALIBRATE'
		A.rgb(.38,.64,.66).move_to(0,-101).text(U)
	def _draw_edge(J,ctx):
		A=ctx;B=J.edge if J.edge is not C else 0;K=(B+1)%6;D,H=I[K],I[(K+1)%6];A.line_width=12;A.rgb(E,.46,.16).move_to(*D).line_to(*H).stroke();A.rgb(E,.7,.24).arc((D[0]+H[0])/2,(D[1]+H[1])/2,7,0,G,F).fill();L,M=c[B];A.text_align=A.CENTER;A.text_baseline=A.MIDDLE;A.font_size=13;A.rgb(.5,.67,.7).move_to(0,-49).text('EDGE DOWN');A.font_size=27;A.rgb(E,.88,.65)
		if M:A.move_to(0,-11).text(L);A.move_to(0,20).text(M)
		else:A.move_to(0,4).text(L)
		A.font_size=16;A.rgb(E,.47,.18).move_to(0,59).text('PORT %d'%d[B])
	def _draw_tilt(B,ctx):A=ctx;A.text_align=A.CENTER;A.text_baseline=A.MIDDLE;A.font_size=14;A.rgb(.45,.65,.68).move_to(0,-44).text('BETWEEN POSES');A.font_size=28;A.rgb(.9,.96,.9).move_to(0,-5).text('%d deg'%N(B.tilt+.5));A.font_size=13;A.rgb(.48,.72,.72).move_to(0,38).text('LAY FLAT OR USE AN EDGE')
	def draw(B,ctx):
		A=ctx;A.save();B._draw_frame(A)
		if B.pose==D:B._draw_compass(A)
		elif B.pose==H:B._draw_edge(A)
		else:B._draw_tilt(A)
		if B.moving:A.text_align=A.CENTER;A.text_baseline=A.MIDDLE;A.font_size=11;A.rgb(E,.55,.2).move_to(0,84).text('HOLD STEADY')
		A.restore()
__app_export__=f