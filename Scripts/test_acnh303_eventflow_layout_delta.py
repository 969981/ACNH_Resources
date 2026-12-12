import unittest
from acnh303_eventflow_full_writer import compile_ir,read_ir,SCHEMA
from acnh303_eventflow_layout_delta import describe,compact_candidate
class LayoutDeltaTest(unittest.TestCase):
    def test_distinct_literal_storage(self):
        params=[{"key":k,"tag":5,"value":"abc"} for k in ("A","B","C")]
        ir={"schema":SCHEMA,"name":"NewFlow","flowchart":"NewFlow","actors":[{"name":"Actor","secondary":"","argument":"","entry":None,"concurrent_clips":1,"actions":["Action"],"queries":[],"params":[]}],"events":[{"name":"Event","type":"ActionEvent","actor_index":0,"operation_index":0,"next":None,"params":params}],"entries":[{"name":"Root","main_event":0,"subflows":[],"variables":[],"reserved":0}]}
        b=compile_ir(ir);c,d=compact_candidate(ir,b)
        self.assertEqual(read_ir(c),ir)
        self.assertEqual(d["external_count"],3)
        self.assertEqual(d["external_shared_targets"],0)
        self.assertEqual(sum(d["regions"].values()),len(c))
        self.assertEqual(describe(b)["external_values"],d["external_values"])
if __name__=="__main__":unittest.main()
