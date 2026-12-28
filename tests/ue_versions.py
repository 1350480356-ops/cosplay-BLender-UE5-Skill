"""Local-only negative and routing tests. No UE process, network, GPU or project is required."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import ue_engine as engine
import ue_mcp_check as mcp
import render_mrq_job as mrq


def dummy(root, minor):
    e=root/'Engine'
    editor=e/'Binaries/Win64/UnrealEditor-Cmd.exe'
    editor.parent.mkdir(parents=True)
    editor.write_bytes(b'not executable')
    info=e/'Build/Build.version'
    info.parent.mkdir()
    info.write_text(json.dumps(dict(MajorVersion=5,MinorVersion=minor,PatchVersion=1)),encoding='utf8')
    if minor==9:
        path=e/'Plugins/MovieScene/MovieRenderGraphPSD/MovieRenderGraphPSD.uplugin'
        path.parent.mkdir(parents=True)
        path.write_text('{}',encoding='utf8')
    return root


class VersionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.project=self.base/'Sample.uproject'
        self.old=dummy(self.base/'one',8)
        self.new=dummy(self.base/'two',9)
        self.roots=[self.old,self.new]

    def test_preference(self):
        self.assertEqual(engine.plan(self.roots)['selected'],'5.9')
        self.assertEqual(engine.plan([self.old])['selected'],'5.8')
        self.assertEqual(engine.plan(self.roots,version='5.8')['selected'],'5.8')
        self.assertRaises(ValueError,engine.plan,[dummy(self.base/'unverified',10)])
        (self.new/'Engine/Build/Build.version').write_text('[]',encoding='utf8')
        self.assertEqual(engine.plan(self.roots)['selected'],'5.8')

    def test_binding(self):
        self.project.write_text('{"EngineAssociation":"5.8"}',encoding='utf8')
        original=self.project.read_bytes()
        result=engine.plan(self.roots,self.project)
        self.assertTrue(result['prefer_59_on_separate_copy'])
        self.assertEqual(result['selected'],'5.8')
        self.assertRaises(ValueError,engine.plan,self.roots,self.project,'5.9')
        self.assertRaises(ValueError,engine.plan,[self.new],self.project)
        self.assertRaises(ValueError,engine.plan,self.roots,self.project,'auto',True)
        self.assertEqual(original,self.project.read_bytes())
        self.project.write_text('{}',encoding='utf8')
        self.assertRaises(ValueError,engine.plan,self.roots,self.project)
        self.project.write_text('{"EngineAssociation":"5.9"}',encoding='utf8')
        self.assertRaises(ValueError,engine.plan,self.roots,self.project,'auto',True)
        self.project.write_text('{"EngineAssociation":"5.9","Plugins":[{"Name":"MovieRenderGraphPSD","Enabled":true}]}',encoding='utf8')
        self.assertTrue(engine.plan(self.roots,self.project,require_psd=True)['psd_enabled_in_project'])

    def test_no_review_downgrade(self):
        path=self.base/'entry.json'
        path.write_text('{"schema":"cos-delivery-1","review_mode":"strict"}',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'conflicts'):
            mrq.model_receipt(path,dict(review_mode='quick',review_manifest=path.name))
        with self.assertRaisesRegex(ValueError,'conflicts'):
            mrq.model_receipt(path,dict(review_mode='quick'))
        path.write_text('{"schema":"cos-classic-delivery-1","review_mode":"quick","review_grid":"2x2"}',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'conflicts'):
            mrq.model_receipt(path,dict(review_mode='strict',review_manifest=path.name))

    def test_cut(self):
        seq,t,c,b=Mock(),Mock(),Mock(),Mock()
        seq.get_playback_start.return_value=0
        seq.get_playback_end.return_value=1
        seq.get_tracks.return_value=[t]
        t.get_class.return_value.get_name.return_value='MovieSceneCameraCutTrack'
        t.get_sections.return_value=[c]
        c.get_class.return_value.get_name.return_value='MovieSceneCameraCutSection'
        c.get_start_frame.return_value=-4
        c.get_end_frame.return_value=1
        c.get_camera_binding_id.return_value.get_editor_property.return_value.to_string.return_value='unique'
        seq.get_bindings.return_value=[b]
        b.get_display_name.return_value='Shot'
        b.get_id.return_value.to_string.return_value='unique'
        b.get_tracks.return_value=[]
        self.assertEqual(mrq.check_cut(seq,'Shot')['start'],0)
        self.assertRaises(ValueError,mrq.check_cut,seq,'Wrong')
        b.get_tracks.return_value=[Mock()]
        self.assertRaises(ValueError,mrq.check_cut,seq,'Shot')
        b.get_tracks.return_value=[]
        t.get_sections.return_value=[c,c]
        self.assertRaises(ValueError,mrq.check_cut,seq,'Shot')

    def test_local_readback(self):
        self.assertRaises(ValueError,mcp.Local,1)
        self.assertRaises(ValueError,mcp.Local(8001).query,'Other.Write',{})
        self.project.write_text('{}',encoding='utf8')
        host=dict(projectFile=str(self.project),processId=8000,engineVersion='5.9.0')
        response=dict(protocolVersion=mcp.VERSION,serverInfo=dict(name='unreal-mcp'),
                      _meta={'com.epicgames.unrealengine/instance':host})
        with patch.object(mcp,'Local') as instance:
            client=instance.return_value
            client.call.return_value=response
            self.assertRaises(ValueError,mcp.probe,8001,self.project,8002,'/Game/Level','Shot')
            client.query.assert_not_called()
            self.assertEqual(client.call.call_count,1)
            client.call.side_effect=[response,dict(tools=[dict(name='call_tool'),dict(name='describe_tools')]),
                                dict(structuredContent=dict(tools={'EditorToolset.'+name:dict(
                                    annotations=dict(readOnlyHint=False,accessMode='write')) for name in mcp.READS}))]
            self.assertRaises(ValueError,mcp.probe,8001,self.project,8000,'/Game/Level','Shot')
            client.query.assert_not_called()


if __name__=='__main__':
    unittest.main()
