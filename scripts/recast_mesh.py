"""Optional cross-engine surface probe for a perspective backplate. Does not edit the scene.
Run in a separate Blender process with --python-exit-code 53, then in an unattended UE editor.
Assumes square pixels, no shift / lens distortion, common origin, UE XYZ = Blender YXZ, world metres -> cm.
Every point checks one object, independently of occluders or transparency. It is not a render difference test.
"""
from pathlib import Path
import sys,math,re,json
def require(ok,why):
    if not ok:raise ValueError(str(why))
def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):
    require(p.suffix.lower()=='.json' and not p.exists(),'Choose a new .json output')
    data=json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)
    with p.open('x',encoding='utf8')as f:f.write(data)
def unproject(c,p):
    w,h=c['size']
    ax=w*c['focal_mm']/c['sensor_mm']
    v=[z+(p[0]-w/2)*x/ax+(h/2-p[1])*y/ax for x,y,z in zip(c['right'],c['up'],c['forward'],strict=True)]
    length=math.hypot(*v)
    return [a/length for a in v]
def project(c,p):
    w,h=c['size']
    delta=[x-y for x,y in zip(p,c['position_m'],strict=True)]
    def dot(a):return sum(x*y for x,y in zip(delta,c[a],strict=True))
    d=dot('forward')
    require(d>0,'Point behind camera')
    scale=w*c['focal_mm']/(c['sensor_mm']*d)
    return [w/2+scale*dot('right'),h/2-scale*dot('up')]
def probe_blender():
    import bpy
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view
    require(bpy.app.background and '--' in sys.argv,'Run from background Blender only')
    src,out=map(Path,sys.argv[sys.argv.index('--')+1:])
    job=load(src)
    sc=bpy.context.scene
    sc.frame_set(int(job.get('frame',sc.frame_current)))
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    factor=sc.unit_settings.scale_length
    require(factor>0 and sc.camera,'No unit or active camera')
    a=sc.camera.evaluated_get(dg)
    c=a.data;r=sc.render;w,h=r.resolution_x,r.resolution_y
    require(c.type=='PERSP' and w>=h and c.sensor_fit!='VERTICAL' and c.shift_x==c.shift_y==0,'Need an unshifted horizontal perspective camera')
    require(r.resolution_percentage==100 and not r.use_border and abs(r.pixel_aspect_x-r.pixel_aspect_y)<1e-6,'Need square pixels, full frame, 100 percent')
    pos=a.matrix_world.translation
    rot=a.matrix_world.to_3x3().normalized()
    require(abs(rot.determinant()-1)<1.e-6,'Remove camera shear or mirrored parent')
    def swap(q):return [float(q.y),float(q.x),float(q.z)]
    cam=dict(position_m=swap(pos*factor),right=swap(rot.col[0]),up=swap(rot.col[1]),forward=swap(-rot.col[2]),sensor_mm=c.sensor_width,focal_mm=c.lens,size=[w,h])
    require(2<=len(job['points'])<=2048,'Provide 2 to 2048 probes')
    tests=[]
    for i,row in enumerate(job['points']):
        x,y=row['px']
        require(0<=x<w and 0<=y<h,'Use pixel centres within the image')
        name=row['object']
        obj=sc.objects[name].evaluated_get(dg)
        require(obj.type=='MESH' and abs(obj.matrix_world.to_3x3().determinant())>1e-15,name+' must be a nonsingular mesh')
        inv=obj.matrix_world.inverted()
        f=c.lens*w/c.sensor_width
        world_ray=(rot@Vector(((x-w/2)/f,(h/2-y)/f,-1.))).normalized()
        ray=swap(world_ray)
        d=inv.to_3x3()@world_ray
        hit,p,normal,face=obj.ray_cast(inv@pos,d.normalized(),depsgraph=dg)
        require(hit,('Blender missed',name,x,y))
        world=obj.matrix_world@p
        v=world_to_camera_view(sc,a,world)
        require(v.z>0 and math.dist([v.x*w,(1-v.y)*h],[x,y])<.1,('Blender lens or surface mismatch',name))
        tests.append(dict(index=i,object=name,ue_label=row.get('ue_label',name),px=[x,y],point_m=swap(world*factor),ray=ray,face=face))
    save(out,dict(frame=sc.frame_current,blender=bpy.app.version_string,source=bpy.path.basename(bpy.data.filepath),camera=cam,points=tests))
    print('Recast samples',len(tests),flush=True)
def probe_unreal():
    import unreal as u
    env=u.SystemLibrary.get_command_line()
    require('-unattended'in env.lower() and '-executepythonscript=' in env.lower(),'Run in a fresh unattended editor')
    def path(k):
        m=re.search(r'(?:^|\s)-'+k+r'=(?:"([^"]+)"|([^\s"]+))',env,re.I)
        require(m,'Missing -'+k)
        p=Path(m[1]or m[2])
        require(p.is_absolute() and p.suffix.lower()=='.json','Use an absolute .json path')
        return p
    job=load(path('MeshJob'));out=path('MeshOutput');src=load(path('MeshSource'))
    require(not out.exists(),'Choose an unused output')
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    level=world.get_path_name().split('.')[0]
    require(level==job['level'],'Load the map specified by level')
    pool=u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    cameras=[a for a in pool if isinstance(a,u.CineCameraActor)and a.get_actor_label()==job['camera_label']]
    require(len(cameras)==1,'Need one matching camera')
    a=cameras[0];c=a.get_cine_camera_component()
    def prop(x,k):return x.get_editor_property(k)
    def vec(x):return list(x.to_tuple())
    o=a.get_actor_location()
    fb=prop(c,'filmback');sw=prop(fb,'sensor_width');sh=prop(fb,'sensor_height')
    w,h=src['camera']['size']
    require(abs(sw/sh-w/h)<.0001,'Match the film gate and aspect ratio')
    require(abs(prop(fb,'sensor_horizontal_offset'))+abs(prop(fb,'sensor_vertical_offset'))<.00001,'Remove filmback offset for this probe')
    cam=dict(size=[w,h],position_m=[x/100 for x in vec(o)],right=vec(a.get_actor_right_vector()),up=vec(a.get_actor_up_vector()),forward=vec(a.get_actor_forward_vector()),focal_mm=prop(c,'current_focal_length'),sensor_mm=sw)
    byname={}
    for z in pool:
        if isinstance(z,u.StaticMeshActor):byname.setdefault(z.get_actor_label(),[]).append(z)
    md=u.GeometryScriptMeshReadLOD()
    md.set_editor_property('lod_type',u.GeometryScriptLODType.RENDER_DATA)
    opt=u.GeometryScriptCopyMeshFromAssetOptions();query=u.GeometryScriptSpatialQueryOptions()
    mm=float(job['max_world_mm']);px=float(job['max_projection_px'])
    require(mm>0 and px>0 and math.isfinite(mm+px),'Set finite positive tolerances')
    results=[]
    for test in src['points']:
        key=test['ue_label'];pt=test['point_m'];xy=test['px']
        candidates=byname.get(key,[])
        hits=[];local_hits=[]
        new_ray=unproject(cam,xy)
        for actor in candidates:
            center,radii=actor.get_actor_bounds(False)
            if any(abs(x*100-y)>s+max(mm/10,3.)for x,y,s in zip(pt,vec(center),vec(radii),strict=True)):continue
            dyn=u.DynamicMesh();mesh=prop(actor.static_mesh_component,'static_mesh')
            require(mesh,'Empty static mesh '+key)
            u.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(mesh,dyn,opt,md)
            require(dyn.get_triangle_count()>0,'Empty RenderData '+key)
            dyn.transform_mesh(actor.get_actor_transform())
            _,tree=dyn.build_bvh_for_mesh()
            source_origin=u.Vector(*[a*100. for a in src['camera']['position_m']])
            for base,direction,target in [(source_origin,test['ray'],hits),(o,new_ray,local_hits)]:
                _,hit,ok=dyn.find_nearest_ray_intersection_with_mesh(tree,base,u.Vector(*direction),query)
                if prop(hit,'hit'):
                    point=[x/100 for x in vec(prop(hit,'hit_position'))]
                    target.append(dict(world_delta_mm=math.dist(pt,point)*1000,mesh=mesh.get_path_name(),triangle=prop(hit,'hit_triangle_id'),point_m=point,actor=actor.get_path_name()))
            del tree,dyn
        projection=math.dist(project(cam,pt),project(src['camera'],pt))
        best=min(hits,key=lambda v:v['world_delta_mm']) if hits else None
        local=min(local_hits,key=lambda v:v['world_delta_mm'])if local_hits else None
        # A small angular offset scales with distance. Keep both errors; never treat world distance as pixel shift.
        cam_depth=sum((p-q)*z for p,q,z in zip(pt,cam['position_m'],cam['forward'],strict=True))
        pixel_pitch_mm=1000*cam_depth*sw/(w*cam['focal_mm'])
        local_limit=float(job.get('max_independent_mm',mm))
        require(0<local_limit<math.inf,'Choose a finite positive independent-ray tolerance')
        results.append(dict(index=test['index'],label=key,px=xy,candidates=len(candidates),hits=len(hits),best=best,independent=local,projection_delta_px=projection,pitch_at_depth_mm=pixel_pitch_mm,independent_tol_mm=local_limit,passed=bool(best and local and best['world_delta_mm']<=mm and projection<=px and local['world_delta_mm']<=local_limit)))
        if len(results)%12==0:u.SystemLibrary.collect_garbage()
    status=bool(results)and all(r['passed']for r in results)
    save(out,dict(passed=status,map=level,engine=u.SystemLibrary.get_engine_version(),camera=cam,world_tol_mm=mm,projection_tol_px=px,probes=results,method='LOD0 RenderData. best uses the identical source ray and origin. independent reconstructs the ray from UE intrinsics and pose. projection_delta_px projects the same source point in the two cameras. For meshes split across multiple actors, choose the closest matching hit to the source point. Does not test visibility, opacity, Nanite detail, shading, depth of field, lighting or sequencing.'))
    u.log('RECAST_MESH count='+str(len(results))+' passed='+str(status))
    require(status,'Surface mismatch. Inspect JSON output.')
if __name__=='__main__':
    if 'unreal' in sys.modules:probe_unreal()
    elif 'bpy' in sys.modules:probe_blender()
    else:raise SystemExit('Use a Blender or Unreal background process')
