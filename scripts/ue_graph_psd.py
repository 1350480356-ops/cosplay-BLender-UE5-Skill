"""UE 5.9 on Windows. Render a new native multilayer PSD using a saved static shot.

Run with -ExecutePythonScript and -PairJob in a separate, unattended editor.
Only exact actor labels are accepted. The original map and queue are read only.
"""
import sys
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import render_mrq_job as classic
from render_mrq_job import check, option


def define_graph(package, spool, cfg, world, actors):
    name=package.rsplit('/',1)[-1]
    directory=package.rsplit('/',1)[0]
    check(not ue.EditorAssetLibrary.does_asset_exist(package),'Choose an unused graph asset name')
    graph=ue.AssetToolsHelpers.get_asset_tools().create_asset(name,directory,ue.MovieGraphConfig,None)
    check(graph,'Could not create a new Movie Render Graph')
    graph.modify()
    def node(c,x,y):
        result=graph.create_node_by_class(c)
        check(result,'Missing graph node '+c.__name__)
        result.set_node_pos_x(x);result.set_node_pos_y(y)
        return result
    def setting(item,k,value,boolean=False):
        item.set_editor_property(('override_b_' if boolean else 'override_')+k,True)
        item.set_editor_property(k,value)
    def chain(key,items):
        if key!='Globals':
            graph.add_output().set_member_name(key)
            graph.add_input().set_member_name(key)
        start=graph.get_input_node()
        pin=key
        for item in items:
            graph.add_labeled_edge(start,pin,item,'')
            start,pin=item,''
        target=graph.get_output_node()
        graph.add_labeled_edge(start,pin,target,key)
        check(len(target.get_input_pin(key).get_connected_nodes())==1,'Unconnected graph branch '+key)
    graph.get_input_node().set_node_pos_x(-1900)
    graph.get_output_node().set_node_pos_x(640)
    opts=node(ue.MovieGraphGlobalOutputSettingNode,-1450,-600)
    setting(opts,'output_directory',ue.DirectoryPath(spool.as_posix()))
    setting(opts,'output_resolution',ue.MovieGraphLibrary.named_resolution_from_size(*cfg['size']))
    setting(opts,'overwrite_existing_output',False,True)
    weights=node(ue.MovieGraphSamplingMethodNode,-970,-600)
    setting(weights,'temporal_sample_count',1)
    warm=node(ue.MovieGraphWarmUpSettingNode,-560,-600)
    setting(warm,'num_warm_up_frames',cfg.get('warm_up',14))
    setting(warm,'emulate_motion_blur',False,True)
    writer=node(ue.MovieGraphImageSequenceOutputNode_MultiLayerPSD,-100,-600)
    bitdepth=ue.MovieGraphPSDBitDepth
    choice=next((getattr(bitdepth,k)for k in dir(bitdepth)if k.upper().replace('_','')=='BITDEPTH16'),None)
    check(choice is not None,'Native 16-bit PSD enum unavailable')
    setting(writer,'bit_depth',choice)
    setting(writer,'file_name_format','{sequence_name}_{frame_number}')
    chain('Globals',[opts,weights,warm,writer])
    for i,(branch,hide)in enumerate(cfg['layers'].items()):
        y=i*720
        sections=[]
        if hide:
            group=node(ue.MovieGraphCollectionNode,-1470,y)
            collection=group.get_editor_property('collection')
            match='Hide_'+branch
            collection.set_collection_name(match)
            criteria=collection.add_condition_group().add_query(ue.MovieGraphConditionGroupQuery_ActorName)
            criteria.set_editor_property('wildcard_search','\n'.join(hide))
            matches=list(collection.evaluate_actors_and_components(world).matching_actors)
            check(len(matches)==len(hide) and {a.get_actor_label()for a in matches}==set(hide),'Actor label mismatch: '+branch)
            modifier=node(ue.MovieGraphModifierNode,-970,y)
            modifier.set_editor_property('modifier_name',match)
            modifier.add_collection(match)
            props=modifier.get_modifier(ue.MovieGraphRenderPropertyModifier)
            if not props:
                props=modifier.add_modifier(ue.MovieGraphRenderPropertyModifier)
            setting(props,'is_hidden',True,True)
            sections.extend([group,modifier])
        painter=node(ue.MovieGraphDeferredRenderPassNode,-485,y)
        setting(painter,'spatial_sample_count',cfg['samples'])
        setting(painter,'anti_aliasing_method',ue.AntiAliasingMethod.AAM_NONE)
        setting(painter,'disable_tone_curve',False,True)
        if cfg.get('tiles',1)>1:
            setting(painter,'enable_high_resolution_tiling',True,True)
            setting(painter,'tile_count',cfg['tiles'])
            setting(painter,'overlap_percentage',float(cfg.get('overlap_percent',12)))
            setting(painter,'allocate_history_per_tile',cfg['tile_history'],True)
            setting(painter,'page_to_system_memory',cfg.get('page_history',False),True)
        layer=node(ue.MovieGraphRenderLayerNode,0,y)
        setting(layer,'layer_name',branch)
        chain(branch,sections+[painter,layer])
    topology=str(graph.get_graph_topology())
    check('DISCONNECTED FROM OUTPUT' not in topology,'Graph contains disconnected nodes')
    check(ue.EditorAssetLibrary.save_loaded_asset(graph),'Cannot save graph')
    return graph,topology


def note_error(executor,pipeline,is_fatal,message):
    failures.append(str(message))
    ue.log_error('COS GRAPH '+str(message))


def finished(executor,success):
    try:
        files=list(folder.rglob('*.psd'))
        info.update(queue_success=bool(success),errors=failures,files=[f.relative_to(folder).as_posix() for f in files])
        info['written']=bool(success and not failures and len(files)==1 and files[0].stat().st_size>128)
        with (folder/'graph_render.json').open('x',encoding='utf8') as f:
            json.dump(info,f,indent=2,ensure_ascii=False)
        ue.log('COS GRAPH END '+str(info['written']))
    finally:
        ue.EditorPythonScripting.set_keep_python_script_alive(False)


def run():
    global folder,info,exec_job,executor,on_finish,on_error,failures,sub,queue,graph
    sys.dont_write_bytecode=True
    cmd=ue.SystemLibrary.get_command_line()
    engine=ue.SystemLibrary.get_engine_version()
    check(sys.platform=='win32' and engine.startswith('5.9.'),'Use the tested Windows 5.9 editor')
    check('-unattended' in cmd.lower() and '-executepythonscript=' in cmd.lower() and '-nullrhi' not in cmd.lower(),'Use a separate rendering editor')
    check(hasattr(ue,'MovieGraphImageSequenceOutputNode_MultiLayerPSD'),'Enable Movie Render Graph PSD Support and restart the copy')
    path=Path(option(cmd,'PairJob'))
    check(path.is_absolute() and path.suffix.lower()=='.json','Provide an absolute -PairJob JSON path')
    cfg=json.loads(path.read_text(encoding='utf-8-sig'))
    project=Path(ue.Paths.convert_relative_path_to_full(ue.Paths.get_project_file_path())).resolve()
    check(project==(path.parent/cfg['project_file']).resolve(),'Project mismatch')
    check(cfg.get('expected_engine','5.9') in ('5.9',engine.split('-')[0]),'Engine mismatch')
    check('review_manifest' in cfg,'Specify the existing review manifest')
    receipt=classic.model_receipt(path,cfg)
    alpha=int(ue.SystemLibrary.get_console_variable_int_value("r.PostProcessing.PropagateAlpha"))
    check(isinstance(cfg.get('transparent_layers',[]),list),'Expected an array of transparent layer names')
    if cfg.get('transparent_layers',[]):
        check(alpha==1,'Enable Alpha Output on the copy and restart before requesting cutouts')
        check(all(name in cfg['layers'] for name in cfg['transparent_layers']),'Check expected transparent layer names')
    take=cfg['take'];layers=cfg['layers']
    check(re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,45}',take),'New alphanumeric take required')
    check(isinstance(layers,dict) and 2<=len(layers)<=12 and list(layers.values())[0]==[],'Use a full image and at least one additional branch')
    check(len({k.lower() for k in layers})==len(layers),'Duplicate layer label')
    w,h=cfg['size']
    check(all(type(n)is int and 1<=n<=30000 for n in (w,h)) and w*h*8*(len(layers)+1)<1900000000,'Reduce standard PSD size or layer count')
    check(type(cfg['samples'])is int and 1<=cfg['samples']<=256,'Set spatial samples')
    check(type(cfg.get('warm_up',14)) is int and 0<=cfg.get('warm_up',14)<=1000,'Check warm-up count')
    tiles=cfg.get('tiles',1)
    check(type(tiles) is int and 1<=tiles<=16,'Use 1 to 16 tiles per axis')
    if tiles>1:
        check(type(cfg.get('tile_history')) is bool,'Decide if temporal features require per-tile history')
        check(type(cfg.get('page_history',False)) is bool and (cfg['tile_history'] or not cfg.get('page_history')),'Paging requires tile history')
        check(0<=cfg.get('overlap_percent',12)<=50,'Set 0 to 50 percent overlap')
    import camera_ue
    cam=camera_ue.read(cfg)
    sub=ue.get_editor_subsystem(ue.MoviePipelineQueueSubsystem)
    queue=sub.get_queue()
    check(not sub.is_rendering() and not queue.get_jobs(),'Editor queue must be empty')
    world=ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    actors=ue.get_editor_subsystem(ue.EditorActorSubsystem).get_all_level_actors()
    for i,(branch,hidden) in enumerate(layers.items()):
        check(branch.lower()!='globals' and re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,42}',branch),'Unique branch names required')
        check(isinstance(hidden,list) and (i==0 or hidden) and all(isinstance(a,str)and a.strip() and not re.search(r'[\r\n*?]',a) for a in hidden),'Use exact nonempty actor labels')
        check(all(sum(a.get_actor_label().lower()==name.lower() for a in actors)==1 for name in hidden),'Actor not uniquely found')
        check(not any(isinstance(a,ue.CameraActor)and a.get_actor_label()in hidden for a in actors),'Cannot hide the camera')
    seq=cfg['sequence']
    check(re.fullmatch('/Game/[A-Za-z0-9_/]+',seq),'Expected a level sequence package')
    sequence=ue.load_asset(seq)
    check(isinstance(sequence,ue.LevelSequence) and sequence.get_playback_end()-sequence.get_playback_start()==1,'Use a one-frame sequence')
    cut=classic.check_cut(sequence,cfg['camera_label'])
    package='/Game/COS_Proof/'+take
    folder=project.parent/'Saved/MovieRenders/COSGraph'/take
    folder.mkdir(parents=True,exist_ok=False)
    graph,topology=define_graph(package,folder,cfg,world,actors)
    (folder/'graph.txt').write_text(topology,encoding='utf8')
    exec_job=queue.allocate_new_job(ue.MoviePipelineExecutorJob)
    exec_job.set_editor_property('job_name',take)
    for key,value in [('map',cfg['level']),('sequence',seq)]:
        exec_job.set_editor_property(key,ue.SoftObjectPath(value+'.'+value.rsplit('/',1)[-1]))
    exec_job.set_graph_preset(graph)
    check(exec_job.get_graph_preset()==graph,'Graph preset was not assigned')
    exec_job.set_is_enabled(True)
    failures=[]
    info=dict(schema='cos-ue-graph-1',engine=engine,graph=package,size=cfg['size'],layers=list(layers),hidden_count={k:len(v)for k,v in layers.items()},samples=cfg['samples'],level=cfg['level'],sequence=seq,detail=receipt,static_camera=cam)
    info.update(tiles=tiles,overlap_percent=cfg.get('overlap_percent',12) if tiles>1 else 0,
                tile_history=cfg.get('tile_history') if tiles>1 else None,page_history=cfg.get('page_history',False) if tiles>1 else False)
    info.update(cut=cut,alpha_output=alpha,transparent_layers=cfg.get('transparent_layers',[]))
    executor=ue.MoviePipelinePIEExecutor()
    on_finish=executor.on_executor_finished_delegate
    on_error=executor.on_executor_errored_delegate
    on_finish.add_callable_unique(finished)
    on_error.add_callable_unique(note_error)
    ue.EditorPythonScripting.set_keep_python_script_alive(True)
    ue.log('COS GRAPH START '+take+' '+str(cfg['size']))
    try:
        sub.render_queue_with_executor_instance(executor)
    except Exception:
        ue.EditorPythonScripting.set_keep_python_script_alive(False)
        raise


if __name__=='__main__':
    import unreal as ue
    run()
