S='_focused'
R=getattr
Q=enumerate
P=range
G=int
F=1.
D=.0
C=True
B=False
import app,imu,math as H,settings as T
from events.input import BUTTON_TYPES as J,Buttons as U
from system.eventbus import eventbus as K
from system.patterndisplay.events import PatternDisable as V,PatternEnable as W
from system.scheduler.events import RequestForegroundPushEvent as X
from tildagonos import tildagonos as E
I=H.pi*2.
Y=1.45
M=.38
L=.35,.55,.8,1.15,1.6,2.2
N=(.258819,-.965926),(.707107,-.707107),(.965926,-.258819),(.965926,.258819),(.707107,.707107),(.258819,.965926),(-.258819,.965926),(-.707107,.707107),(-.965926,.258819),(-.965926,-.258819),(-.707107,-.707107),(-.258819,-.965926)
O=(D,-109.),(94.4,-54.5),(94.4,54.5),(D,109.),(-94.4,54.5),(-94.4,-54.5)
class A(app.App):
	def __init__(A,config=None):
		super().__init__();A.config=config;A.buttons=U(A);A.opened=B;A.active=C;A.cleaned=B;A.restore_pattern=T.get('pattern_generator_enabled',C);G,I,L=imu.acc_read();J=H.sqrt(G*G+I*I);A.directed=J>1.8
		if A.directed:A.down_x=I/J;A.down_y=G/J
		else:A.down_x=D;A.down_y=F
		A.phase=D;A.idle_phase=D;A.speed_index=2;A.levels=[D]*12;A.colors=[(0,0,0)]*12;A.was_focused=B;E.set_led_power(C);K.emit(V())
	def _update_down(A,elapsed):
		G=elapsed;I,J,O=imu.acc_read();E=H.sqrt(I*I+J*J)
		if A.directed:
			if E<F:A.directed=B;return
		elif E>1.8:A.directed=C;A.phase=D
		else:return
		M=J/E;N=I/E;L=G/(.12+G)if G>0 else 0;A.down_x+=L*(M-A.down_x);A.down_y+=L*(N-A.down_y);K=H.sqrt(A.down_x*A.down_x+A.down_y*A.down_y)
		if K>1e-06:A.down_x/=K;A.down_y/=K
	def _brightness(B,level):
		E=B.phase*B.phase if B.phase<F else B.phase;A=E-level
		if A<-.08 or A>M:return D
		if A<0:C=F+A/.08
		else:C=F-A/M
		return C*C
	def _colour(C,brightness):A=brightness;B=A*A;return G(255*A),G(25*A+185*B),G(4*A+55*B)
	def _write_leds(A):
		if not A.directed:
			D=.1+.03*H.sin(A.idle_phase*I);C=G(10*D),G(30*D),G(100*D)
			for B in P(12):A.levels[B]=D;A.colors[B]=C;E.leds[B+1]=C
			E.leds.write();return
		for(B,J)in Q(N):L=J[0]*A.down_x+J[1]*A.down_y;M=(L+F)*.5;K=A._brightness(M);A.levels[B]=K;C=A._colour(K);A.colors[B]=C;E.leds[B+1]=C
		E.leds.write()
	def background_update(A,delta):
		if not A.active:return
		C=min(max(delta,0),100)/1e3;A._update_down(C)
		if A.directed:A.phase=(A.phase+L[A.speed_index]*C)%Y
		else:A.idle_phase=(A.idle_phase+C*.35)%F
		A._write_leds();D=R(A,S,B)
		if A.was_focused and not D:A.buttons.clear()
		A.was_focused=D
	async def background_task(A):
		try:await super().background_task()
		finally:A._cleanup()
	def update(A,delta):
		if not A.opened:K.emit(X(A));A.opened=C
		if not R(A,S,B):return C
		if A.buttons.get(J['CANCEL']):A.buttons.clear();A.minimise();return C
		if A.buttons.get(J['UP']):A.buttons.clear();A.speed_index=min(len(L)-1,A.speed_index+1)
		if A.buttons.get(J['DOWN']):A.buttons.clear();A.speed_index=max(0,A.speed_index-1)
		return C
	def _cleanup(A):
		if A.cleaned:return
		A.cleaned=C;A.active=B
		for D in P(1,13):E.leds[D]=0,0,0
		E.leds.write()
		if A.restore_pattern:K.emit(W())
	def deinit(A):A._cleanup()
	def _hex_path(C,ctx):
		A=ctx;A.begin_path();A.move_to(*O[0])
		for B in O[1:]:A.line_to(*B)
		A.close_path()
	def draw(C,ctx):
		A=ctx;A.save();A.rgb(.008,.02,.04).rectangle(-120,-120,240,240).fill();C._hex_path(A);A.line_width=2;A.rgb(.1,.36,.48).stroke()
		for(T,F)in Q(N):D=F[0]*92;E=F[1]*92;G,H,J=C.colors[T];A.rgb(.035,.07,.09);A.arc(D,E,7,0,I,B).fill();A.rgba(G/255,H/255,J/255,.2);A.arc(D,E,9,0,I,B).fill();A.rgb(G/255,H/255,J/255);A.arc(D,E,4,0,I,B).fill()
		if C.directed:K=C.down_x*35;M=C.down_y*35;O=C.down_x*19;P=C.down_y*19;R=-C.down_y*6;S=C.down_x*6;A.line_width=4;A.rgb(.3,.78,.92).move_to(0,0).line_to(K,M).stroke();A.begin_path();A.move_to(K,M);A.line_to(O+R,P+S);A.line_to(O-R,P-S);A.close_path().fill()
		else:A.font_size=13;A.text_align=A.CENTER;A.text_baseline=A.MIDDLE;A.rgb(.3,.65,.78).move_to(0,0).text('FLAT')
		A.text_align=A.CENTER;A.text_baseline=A.MIDDLE;A.font_size=15;A.rgb(.58,.84,.88).move_to(0,-54).text('LED FALL');A.font_size=17;A.rgb(.92,.96,.9).move_to(0,54).text('SPEED %d / %d'%(C.speed_index+1,len(L)));A.font_size=10;A.rgb(.38,.62,.68).move_to(0,72).text('UP / DOWN');A.move_to(0,104).text('CANCEL = BACKGROUND');A.restore()
__app_export__=A