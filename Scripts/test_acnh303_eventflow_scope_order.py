import unittest
from acnh303_eventflow_scope_order import traverse
from acnh303_eventflow_full_writer import compile_ir,read_ir,SCHEMA
class ScopeOrderTest(unittest.TestCase):
    def test_native_cases(self):
        es=[{"name":"Switch","type":"SwitchEvent","actor_index":0,"operation_index":0,"cases":[{"value":1,"target":1},{"value":0,"target":2}],"params":[]},{"name":"First","type":"SubFlowEvent","flowchart":"","entrypoint":"Empty","next":None,"params":[]},{"name":"Second","type":"SubFlowEvent","flowchart":"","entrypoint":"Empty","next":None,"params":[]}]
        ir={"schema":SCHEMA,"case_order":"native","name":"NewFlow","flowchart":"NewFlow","actors":[{"name":"Actor","secondary":"","argument":"","entry":None,"concurrent_clips":1,"actions":[],"queries":["Query"],"params":[]}],"events":es,"entries":[{"name":"Root","main_event":0,"subflows":[1,2],"variables":[],"reserved":0},{"name":"Empty","main_event":None,"subflows":[],"variables":[],"reserved":0}]}
        self.assertEqual(traverse(es,0)[1],[1,2])
        b=compile_ir(ir);self.assertEqual(read_ir(b,preserve_case_order=True),ir)
        self.assertEqual(read_ir(b)["events"][0]["cases"],list(reversed(es[0]["cases"])))
if __name__=="__main__":unittest.main()
