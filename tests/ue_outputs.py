"""Small local image fixtures. No editor, user assets or review credentials."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import numpy as np
from PIL import Image
from psd_tools import PSDImage

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import print_density as density
import ue_psd_check as psd
import ue_compare as compare


class Outputs(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.record=dict(schema='cos-ue-graph-1',engine='5.9.0',graph='/Game/COS_Proof/Test',
                         layers=['Beauty','Foreground'],size=[18,16],transparent_layers=['Foreground'],
                         files=['input.psd'],alpha_output=1,errors=[],queue_success=True,written=True)
        self.check=self.base/'graph_render.json'
        self.source=self.base/'input.psd'
        self.dest=self.base/'output.psd'

    def graph(self, opaque=False, same=False):
        doc=PSDImage.new('RGBA',(18,16),depth=16)
        for i,name in enumerate(['beauty','Foreground']):
            layer=Image.new('RGBA',doc.size,(212,21,0 if same else i*78,255))
            layer.putpixel((2,9),(0,245,53,255 if opaque else 0))
            doc.create_pixel_layer(layer,name=name)
        doc.save(self.source)
        self.check.write_text(json.dumps(self.record),encoding='utf8')

    def test_layers(self):
        self.graph()
        before=psd.digest(self.source)
        report=psd.process(self.check,self.dest)
        self.assertEqual(psd.digest(self.source),before)
        self.assertEqual(psd.digest(self.source,after_resources=True),psd.digest(self.dest,after_resources=True))
        self.assertEqual(density.check(self.dest)['ppi'],300)
        self.assertEqual(len(report['layers']),2)
        self.assertEqual(report['layers'][1]['clear_pixels'],1)
        self.assertRaises(ValueError,psd.process,self.check,self.dest)

    def test_block_invalid(self):
        self.graph(opaque=True)
        with self.assertRaisesRegex(ValueError,'foreground transparency'):
            psd.process(self.check,self.dest)
        self.graph(same=True)
        with self.assertRaisesRegex(ValueError,'Duplicate RGB'):
            psd.process(self.check,self.dest)
        self.record['queue_success']=False
        self.graph()
        self.assertRaises(ValueError,psd.process,self.check,self.dest)
        self.record.update(queue_success=True,files=['../input.psd'])
        self.graph()
        self.assertRaises(ValueError,psd.process,self.check,self.dest)
        self.assertFalse(self.dest.exists())

    def test_measure(self):
        a=np.zeros((307,43,3),dtype=np.uint16)
        b=a.copy()
        b[260:]=2570
        identical=compare.metrics(a,a)
        self.assertEqual(identical['luma_ssim'],1)
        self.assertEqual(identical['mae8'],0)
        delta=compare.metrics(a,b)
        self.assertLess(delta['luma_ssim'],1)
        self.assertAlmostEqual(delta['mae8'],470/307,places=4)
        self.assertAlmostEqual(delta['max_diff_over_8_pct'],4700/307,places=3)
        self.assertEqual(delta['p99max8'],10)

    def test_camera_lock(self):
        a=dict(schema='cos-ue-device-1',queue_success=True,passed=True,exr_files=['a.exr'],
               static_camera=dict(camera=dict(size=[18,16],focal_mm=40),level='level'),
               engine='5.8.4',take='A',size=[18,16],queue='queue',job='job',sequence='seq',level='level',
               selected='Deferred',samples=[8,1],detail={'frame':1},
               capability=dict(rhi='RHI',feature_level='SM6',adapter='test'))
        b=dict(copy.deepcopy(a),engine='5.9.0',take='B')
        compare.pair(a,b)
        self.assertRaises(ValueError,compare.pair,a,a)
        self.assertRaises(ValueError,compare.pair,a,dict(b,samples=[1,1]))
        self.assertRaises(ValueError,compare.pair,a,dict(b,selected='PathTracer'))
        self.assertRaises(ValueError,compare.pair,a,dict(b,cut={'guid':'unknown'}))
        b['static_camera']['camera']['focal_mm']=41
        self.assertRaises(ValueError,compare.pair,a,b)


if __name__=='__main__':
    unittest.main()
