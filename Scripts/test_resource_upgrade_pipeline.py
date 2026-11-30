import tempfile
import unittest
from pathlib import Path
from resource_upgrade_pipeline import image_queue, run
from test_resource_upgrade import populate

def file(h):
    return {"category":"image:FtrIcon","sha256":h,"bytes":1}

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.old={"files":{"Model/A":file("a"),"Model/B":file("b")}}
        self.new={"files":{"Model/A":file("a"),"Model/C":file("c")}}

    def test_without_history(self):
        r=image_queue(self.old,self.new)
        self.assertEqual(r["counts"],{"decode_or_current_cache":2})
        self.assertEqual(r["removed_sources"],["Model/B"])

    def test_with_history(self):
        h={"schema":1,"historical_only":True,"partial":False,"results":[
            {"source":"Model/A","status":"historical_png_reused","source_sha256":"a"},
            {"source":"Model/C","status":"needs_decode"}]}
        r=image_queue(self.old,self.new,h)
        self.assertEqual(r["counts"],{"reuse_verified_historical":1,"decode_or_current_cache":1})
        h["results"][0]["source_sha256"]="wrong"
        with self.assertRaises(ValueError):
            image_queue(self.old,self.new,h)

    def test_partial_and_missing(self):
        for partial in (True,False):
            with self.assertRaises(ValueError):
                image_queue(self.old,self.new,{"schema":1,"historical_only":True,
                                               "partial":partial,"results":[]})

    def test_failure_manual_review(self):
        h={"schema":1,"historical_only":True,"partial":False,"results":[
            {"source":"Model/A","status":"failed"},{"source":"Model/C","status":"needs_decode"}]}
        self.assertEqual(image_queue(self.old,self.new,h)["counts"]["manual_review"],1)

    def test_output_inside_rom_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            a,b=root/"a",root/"b"
            populate(a);populate(b)
            with self.assertRaises(ValueError):
                run(a,b,"a","b",a/"report")
