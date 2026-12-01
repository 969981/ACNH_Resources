import unittest
from acnh303_eventflow_metadata_audit import node_diffs,meta_compare
class AuditTest(unittest.TestCase):
    def test_tag_and_value(self):
        a=("ActionEvent","A","X",None,None,None,{"x":(0,"foo"),"y":(2,1)})
        b=("ActionEvent","A","X",None,None,None,{"x":(5,"foo"),"y":(2,2)})
        d=node_diffs(a,b)["parameters"]
        self.assertEqual(d["x"]["kind"],"parameter_tag")
        self.assertEqual(d["y"]["kind"],"parameter_value")
    def test_metadata_default(self):
        def m(bits):
            return {"entries":{"Root":{"variables":{"v":{"tag":2,"semantic":bits,"raw_hex":str(bits)}},"subflow_targets":[],"reserved":0}},"actors":[]}
        self.assertEqual(meta_compare(m(1),m(1)),[])
        self.assertEqual(meta_compare(m(1),m(2))[0]["category"],"vardef_semantic")
if __name__=="__main__":unittest.main()
