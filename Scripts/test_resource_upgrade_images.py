import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from resource_upgrade_images import process, source_list
from resource_upgrade_inventory import SUFFIX


class ImageCacheTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.rom=self.root/"rom"
        self.p=self.rom/"Model"/("Layout_FtrIcon_Test"+SUFFIX)
        self.p.parent.mkdir(parents=True)
        self.p.write_bytes(b"container-a")
        self.cache=self.root/"cache"
        self.out=self.root/"out"
        self.decoder=self.root/"decoder"
        self.extract=patch("resource_upgrade_images.extract",side_effect=self.fake_extract).start()
        self.convert=patch("resource_upgrade_images.convert",side_effect=self.fake_convert).start()
        self.addCleanup(patch.stopall)

    def fake_extract(self,path,rel):
        return path.read_bytes(), [{"native_textures":[{"name":"Test"}],"bntx_bytes":b"same-bntx"}]

    def fake_convert(self,decoder,blob,temp,timeout):
        p=temp/"test.png"
        Image.new("RGBA",(2,2),(1,2,3,255)).save(p)
        return [(p,{}, {})]

    def export(self,out=None):
        return process(source_list(self.rom)[0],self.decoder,self.cache,out or self.out)

    def test_cold_then_warm(self):
        a=self.export()
        b=self.export(self.root/"new-version")
        self.assertEqual(a["status"],"decoded")
        self.assertEqual(b["status"],"source_cache_hit")
        self.assertEqual(self.extract.call_count,1)
        self.assertEqual(self.convert.call_count,1)
        self.assertEqual(a["png"],b["png"])

    def test_changed_container_same_bntx(self):
        self.export()
        self.p.write_bytes(b"container-b")
        self.assertEqual(self.export(self.root/"new")["status"],"bntx_cache_hit")
        self.assertEqual(self.convert.call_count,1)

    def test_cache_corruption_fails(self):
        self.export()
        next(self.cache.rglob("image.png")).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.export()

    def test_output_conflict_fails(self):
        a=self.export()
        (self.out/a["output"]).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.export()

    def test_name_mismatch_fails(self):
        self.extract.side_effect=lambda p,r:(p.read_bytes(),[{"native_textures":[{"name":"Other"}],"bntx_bytes":b"x"}])
        with self.assertRaises(ValueError):
            self.export()
        self.convert.assert_not_called()

    def test_multiple_textures_fail(self):
        self.extract.side_effect=lambda p,r:(p.read_bytes(),[{"native_textures":[{"name":"Test"},{"name":"Other"}],"bntx_bytes":b"x"}])
        with self.assertRaises(ValueError):
            self.export()
        self.convert.assert_not_called()

    def test_family_separation(self):
        q=self.rom/"Model"/("Layout_ClosetIcon_Test"+SUFFIX)
        q.write_bytes(b"other")
        self.assertEqual({r[3] for r in source_list(self.rom)},{"ClosetIcon/Test.png","FtrIcon/Test.png"})
