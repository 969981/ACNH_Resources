import unittest
from acnh303_eventflow_full_writer import compile_ir,read_ir,SCHEMA
from acnh303_eventflow_pointer_semantics import audit
class FullWriterTest(unittest.TestCase):
    def test_empty(self):
        ir={"schema":SCHEMA,"name":"NewFlow","flowchart":"NewFlow","actors":[],"events":[],"entries":[{"name":"Root","main_event":None,"subflows":[],"variables":[],"reserved":0}]}
        b=compile_ir(ir);self.assertEqual(read_ir(b),ir);self.assertFalse(audit(b)["unknown"]);self.assertEqual(compile_ir(ir),b)
    def test_join(self):
        ir={"schema":SCHEMA,"name":"NewFlow","flowchart":"NewFlow","actors":[],"events":[{"name":"Fork","type":"ForkEvent","join":2,"forks":[1]},{"name":"Branch","type":"JoinEvent","next":None},{"name":"Join","type":"JoinEvent","next":None}],"entries":[{"name":"Root","main_event":0,"subflows":[],"variables":[],"reserved":0}]}
        b=compile_ir(ir);self.assertEqual(read_ir(b),ir)
if __name__=="__main__":unittest.main()
