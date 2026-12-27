"""Exercise the real package/issuer boundary without a login, a service or any production keys."""
from pathlib import Path
import io
import json
import os
import struct
import sys
import tempfile
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'scripts'),str(root/'tests'),str(root/'supervisor')]
import blind
import blind_flow
import trial_support
import auto_blind
import visual
from review_identity import MODE

def run():
    stages=[]
    export=blind.export_packet
    with tempfile.TemporaryDirectory(prefix='cos-packet-') as temp:
        with patch.dict(os.environ,ProgramData=temp,TEMP=temp):
            import issuer

        def cross(sheet,stage,builder,folder,role=None,home=None):
            result=export(sheet,stage,builder,folder,role,home)
            manifest,photos=blind.review_packet(folder)
            mem=io.BytesIO()
            auto_blind.package(folder.resolve(),manifest,"vision-test",mem)
            data=mem.getvalue()
            with tempfile.TemporaryDirectory(dir=temp) as scratch:
                target=Path(scratch)
                issuer.unpack(io.BytesIO(struct.pack("<q",len(data))+data),target)
                assert json.loads((target/'selection.json').read_bytes())=={"model":"vision-test","protocol":MODE}
                assert issuer.verified_job(target)==manifest
                assert set(p.name for p in target.iterdir())=={
                    'manifest.json','rubric.json','selection.json',
                    *(k+'.png' for k in manifest['images'])}
                actual=[]
                for ix,(batch,keys) in enumerate(visual.plan(manifest)):
                    actual.extend(s['id'] for s in batch)
                    content=visual.display(target,manifest,batch,keys,photos,list(photos)[:3])
                    assert sum(v.get('type')=='image' for v in content)>=4
                    assert all(v.get('type') in ('text','image') for v in content)
                    schema=visual.response_schema(batch,keys,photos,ix==0)
                    assert schema['additionalProperties'] is False
                    assert visual.confirm_schema(batch)['properties']['reviewed_ids']['items']['enum']==[v['id'] for v in batch]
                assert actual==[s['id'] for s in manifest['subjects']]
                stages.append(stage)
            return result

        with trial_support.Trial() as trial, patch.object(blind,'export_packet',side_effect=cross):
            for layout,legacy in [(None,False),('3x2',False),('4x4',True)]:
                with tempfile.TemporaryDirectory(dir=temp) as job:
                    blind_flow.exercise(Path(job),trial,layout,legacy)
        assert set(stages)=={'detail','frame','zoom'}
        print('PACKET_PROTOCOL_OK',len(stages),'detail, frame, zoom')

if __name__=='__main__':
    run()
