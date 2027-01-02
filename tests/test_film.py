# blender -b --factory-startup -P tests/test_film.py : from a video to a finished video in an ordinary scene, without the AI: what the cutout would write is drawn here
import bpy,sys,os,json,math,subprocess,tempfile,shutil
import numpy as np
from mathutils import Euler,Matrix,Vector
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'..','addon'))
import interloper;from interloper import film,camtrack,person,work
bpy.ops.wm.read_factory_settings(use_empty=True);interloper.register();s=bpy.context.scene;f=s.interloper_film;bad=0
def ok(t,what,more=''):
    global bad
    bad+=not t;print('TEST','ok  ' if t else 'FAIL',what,more,flush=True)
D=tempfile.mkdtemp(prefix='interloper_film_');N,W,H=12,160,120
def movie(name,w=W,h=H,sound=True):
    p=os.path.join(D,name);a=['-f','lavfi','-i','sine=440:d=%.3f'%(N/24)] if sound else []
    subprocess.run(['ffmpeg','-loglevel','error','-y','-f','lavfi','-i','testsrc2=s=%dx%d:r=24:d=%.4f'%(w,h,N/24),*a,'-pix_fmt','yuv420p',*(['-c:a','aac'] if sound else []),p],check=True);return p
def tracked(name,video):
    """What CamTrack AR writes: one second of walking ahead at 1.5 m"""
    key=lambda k,x,y,z:'<Key Time="%d"><Value><FXPoint3_32f X="%f" Y="%f" Z="%f"/></Value></Key>'%(round(k*1000/24),x,y,z);u=1000/2.8352
    o='<A><MediaAsset><Filename>%s</Filename></MediaAsset><AudioVideoSettings><Width>%d</Width><Height>%d</Height><FrameRate>24</FrameRate><FrameCount>%d</FrameCount></AudioVideoSettings><CameraLayer><PropertyManager><position><Animation>%s</Animation></position><orientation><Animation>%s</Animation></orientation><zoom><Default><float>%f</float></Default></zoom></PropertyManager></CameraLayer></A>'%(video,W,H,N,''.join(key(k,0,1.5*u,-k*.03*u) for k in range(N)),''.join(key(k,0,0,0) for k in range(N)),.75*W)
    p=os.path.join(D,name);open(p,'w').write(o);return p
v=movie('tripod.mp4');t=movie('walk.mp4');silent=movie('silent.mp4',90,160,False);tracked('walk.hfcs','walk.mp4')
ok(camtrack.find(t,D)[0] is not None and camtrack.find(v,D)[0] is None,'a track counts only for its own video')
# ---- a video from a tripod
f.high,f.down,f.lens=1.2,.3,26;s.cursor.location=(2,3,.5);n=film.bring(s,v);c=f.camera;bpy.context.view_layer.update()
M=c.matrix_world;ok(n==N and f.length==N and (M.translation-Vector((2,3,1.7))).length<1e-4,'tripod: at the cursor, as high as said',M.translation.to_tuple(3))
ok(abs((M.to_quaternion()@Vector((0,0,-1))).z+math.sin(.3))<1e-4 and abs(c.data.lens-36*26/34.616)<.02,'looks down as said, with the lens of the phone',round(c.data.lens,2))
ok((s.render.resolution_x,s.render.resolution_y,s.render.fps,s.frame_end)==(W,H,24,N),'size, speed and length of the video')
a=film.strips(s);ok(len(a)==1 and a[0].type=='SOUND','its sound is on the timeline')
f.high,f.down,f.roll=1.,-.1,.2;bpy.context.view_layer.update();M=c.matrix_world;d=M.to_quaternion().conjugated()@Vector((0,0,-1));ok(abs(M.translation.z-1.5)<1e-4 and abs(math.atan2(-d.z,math.hypot(d.x,d.y))+.1)<1e-4 and abs(math.atan2(-d.x,-d.y)-.2)<1e-4,'changing height and tilt moves the camera at once')
f.lens=52;s.frame_set(3);ok(abs(c.data.lens-2*36*26/34.616)<.03 and abs(f['zoom']-c.data.lens/36)<1e-4,'and the lens');f.high,f.down,f.roll,f.lens=1.2,.3,0,26
# ---- the next one goes on, then others
f.steady=False;film.bring(s,t,True);ok(len(f.shots)==2 and f.start==N+1 and s.frame_end==2*N,'a second clip comes after the first')
def eye(k):s.frame_set(k);bpy.context.view_layer.update();return s.camera.matrix_world.copy()
A,B=eye(N),eye(N+1);ok((A.translation-B.translation).xy.length<1e-3 and abs(B.translation.z-2.)<1e-3,'it starts where the last one ended, as high as it was filmed',(A.translation.to_tuple(2),B.translation.to_tuple(2)))
E_=eye(2*N);ok(abs((E_.translation-B.translation).xy.length-.03*(N-1))<2e-3,'and walks on',round((E_.translation-B.translation).xy.length,3))
film.bring(s,silent,True);ok(len(f.shots)==3 and len(film.strips(s))==2,'a video without sound is fine',[(q.name,q.left_handle,q.right_handle,q.sound.samplerate) for q in film.strips(s)])
f.high=.7;film.pick(f,0);ok(abs(f.high-1.2)<1e-6 and abs(f.shots[2].camera['still'][0]-.7)<1e-6,'every clip has its own height');film.pick(f,2);f.high=1.2
bpy.ops.interloper.row(how='REMOVE');bpy.ops.interloper.row(how='REMOVE');ok(len(f.shots)==1 and s.frame_end==N and len(film.strips(s))==1,'clips taken out again')
f.own=.5;ok(abs(film.strips(s)[0].volume-.5)<1e-6,'how loud it is')
# ---- a camera that was tracked somewhere else
u=bpy.data.objects.new('Tracked',bpy.data.cameras.new('Tracked'));s.collection.objects.link(u);p=bpy.data.objects.new('up',None);s.collection.objects.link(p);u.parent=p;p.scale=(2,2,2);p.rotation_euler=(.1,.2,.3);u.data.sensor_fit='AUTO';u.data.lens=30
for k,(x,r) in {1:((0,0,1),(1.2,0,0)),N:((1,.5,1.2),(1.4,.1,.6))}.items():
    u.location,u.rotation_euler=x,r
    for q in('location','rotation_euler'):u.keyframe_insert(q,frame=k)
f.plain,f.ground='SCENE',.25
for path,(w,h) in((v,(W,H)),(silent,(90,160))):
    s.render.resolution_x,s.render.resolution_y=w,h;s.camera=u;film.bring(s,path);worst=0;dg=bpy.context.evaluated_depsgraph_get()
    for k in range(1,f.length+1):
        s.frame_set(k);bpy.context.view_layer.update()
        for z in((0,0,-3),(1,.4,-4)):
            from bpy_extras.object_utils import world_to_camera_view as see
            X=f.camera.matrix_world@Vector(z);worst=max(worst,(see(s,f.camera,X).xy-see(s,u,X).xy).length)
    ok(worst<2e-3 and abs(f.place.location.z-.25)<1e-6,'a tracked camera is taken over exactly, %dx%d'%(w,h),'%.6f of the picture'%worst)
try:s.camera=f.camera;film.bring(s,v);ok(False,'its own camera')
except RuntimeError as e:ok('another clip' in str(e),'never its own camera')
film.drop(f);bpy.data.objects.remove(u);bpy.data.objects.remove(p)
# ---- somebody stands in an ordinary scene: drawn, 3 m away
f.plain,f.high,f.down,s.cursor.location='STILL',1.6,.2,(0,0,0);film.bring(s,v);out=os.path.join(f.folder,'cutout');col=(.5,.35,.25)
E=person.Eye(f.camera,W,H);yy,xx=np.mgrid[0:H,0:W];yy=(yy+.5)/H;xx=(xx+.5)/W;man=(abs(xx-.5)<.09)&(yy>.12)
z=next(y for y in np.linspace(.5,1,200) if (lambda q:q[0].z+q[1].z*3<0)(E.ray(1,.5,y)));man&=yy<z
def pic(name,a,raw):
    os.makedirs(out+'/'+name,exist_ok=True);im=bpy.data.images.new('t',W,H,alpha=True,float_buffer=raw);im.colorspace_settings.name='Non-Color' if raw else 'sRGB';im.pixels=a[::-1].astype(np.float32).ravel()
    p=out+'/'+name+'/0001.png'
    if raw:
        q=bpy.data.scenes.new('t');q.view_settings.view_transform='Raw';i=q.render.image_settings;i.file_format,i.color_mode,i.color_depth='PNG','BW','16';im.save_render(p,scene=q);bpy.data.scenes.remove(q)
    else:im.file_format='PNG';im.filepath_raw=p;im.save()
    for k in range(2,N+1):shutil.copy(p,out+'/'+name+'/%04d.png'%k)
a=np.zeros((H,W,4));a[...,:3]=col;a[...,3]=man
for n in('person','light'):pic(n,a,False)
a=np.zeros((H,W,4));a[...,:3]=(man*3/16)[...,None];a[...,3]=1;pic('depth',a,True)
json.dump({'frames':N,'size':[W,H],'layers':[{'scale':1,'people':[[k,3.,float(man.mean()),.5,.5,float(yy[man].max()),.12,1,1] for k in range(1,N+1)]}]},open(out+'/clip.json','w'))
f.person=person.add(out,s,f.camera)[0];ob=f.person
me=bpy.data.meshes.new('g');me.from_pydata([(-9,-9,0),(9,-9,0),(9,9,0),(-9,9,0)],[],[(0,1,2,3)]);g=bpy.data.objects.new('ground',me);s.collection.objects.link(g)
l=bpy.data.objects.new('Sun',bpy.data.lights.new('Sun','SUN'));l.data.energy,l.rotation_euler=3,(.2,-.9,0);s.collection.objects.link(l);s.world=s.world or bpy.data.worlds.new('w');s.world.use_nodes=True;s.world.node_tree.nodes.clear()
ok(film.check(bpy.context)==[],'the walk fits',film.check(bpy.context))
r=s.render;r.resolution_x,r.resolution_y=W,H;film.look(bpy.context)
def shot(engine,view='Standard',e=0.):
    r.engine=engine;s.view_settings.view_transform,s.view_settings.exposure=view,e;person.gains(s);bpy.context.view_layer.update()
    if engine=='CYCLES':s.cycles.samples,s.cycles.device,s.cycles.use_denoising=16,'CPU',False
    r.filepath=D+'/r.png';r.image_settings.file_format='PNG';bpy.ops.render.render(write_still=True);im=bpy.data.images.load(r.filepath);im.reload();v=np.array(im.pixels[:]).reshape(H,W,4)[::-1][...,:3];bpy.data.images.remove(im);return v
s.frame_set(5);ob['room_light']=0.;ob.update_tag()
for view,e,tol in(('Standard',0,.02),('Standard',1.5,.02),('AgX',0,.05),('AgX',1.7,.05),('Filmic',0,.05)):
    x=shot('CYCLES',view,e)[55:65,75:85].mean((0,1));ok(np.abs(x-col).max()<tol,'lit as filmed looks like the clip, %s, exposure %.1f'%(view,e),x.round(3))
ob['room_light']=1.;ob.update_tag();full=shot('CYCLES');ob.hide_render=True
for b in film.cast(f):b.hide_render=True
none=shot('CYCLES')
for b in film.cast(f):b.hide_render=False
dark=(full.mean(2)<none.mean(2)*.6)&~man&(none.mean(2)>.1);ok(dark.sum()>60,'they throw a shadow on the floor',int(dark.sum()))
if '--eevee' in sys.argv:
    x=shot('BLENDER_EEVEE');ok(np.abs(x[55:65,75:85]-full[55:65,75:85]).max()<.25 and x[man].max()<=1.01,'EEVEE shows them too',(x[60,80].round(2),full[60,80].round(2)))
# ---- the film
r.engine,s.cycles.samples,s.cycles.device='CYCLES',1,'CPU';r.image_settings.file_format='OPEN_EXR';r.filepath='//mine/####';keep=(r.filepath,r.image_settings.file_format,r.use_overwrite,r.use_sequencer)
film.shoot(bpy.context);d=film.pictures(s);p=s.get('interloper_result','');ok(len(film.numbered(s,d))==N and os.path.isfile(p),'pictures and a video',os.path.basename(p))
ok(keep==(r.filepath,r.image_settings.file_format,r.use_overwrite,r.use_sequencer),'the settings of the scene are as they were',(r.filepath,r.image_settings.file_format))
q=json.loads(subprocess.run(['ffprobe','-loglevel','error','-show_streams','-of','json',p],capture_output=True,text=True).stdout)['streams'];ok(sorted(x['codec_type'] for x in q)==['audio','video'] and next(x for x in q if x['codec_type']=='video')['nb_frames']==str(N),'with sound and every picture',[(x['codec_name'],x.get('nb_frames')) for x in q])
was={n:os.path.getmtime(d+'/'+n) for n in os.listdir(d)};os.remove(d+'/0004.png');film.shoot(bpy.context,False);new=[n for n in sorted(os.listdir(d)) if os.path.getmtime(d+'/'+n)!=was[n]];ok(new==['0004.png'],'going on renders only what is missing',new)
# ---- the file, and everything away again
b=D+'/x.blend';bpy.ops.wm.save_as_mainfile(filepath=b);bpy.ops.wm.open_mainfile(filepath=b);s=bpy.context.scene;f=s.interloper_film;ok(f.camera and f.person and person.everyone(f.place)[0],'saved and opened again')
mine=bpy.data.objects.new('Mine',None);s.collection.objects.link(mine);film.join_group(f,s,[mine]);bpy.ops.interloper.row(how='REMOVE');ok({o.name for o in s.objects}=={'Mine','ground','Sun'} and not film.strips(s),'taken out: only your own things are left',[o.name for o in s.objects])
interloper.unregister();interloper.register();ok(True,'off and on again');shutil.rmtree(D,ignore_errors=True);print('TEST done,',bad,'bad')
