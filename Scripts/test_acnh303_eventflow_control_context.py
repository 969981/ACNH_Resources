import unittest
from acnh303_eventflow_control_context import entry_context,describe
class ContextTest(unittest.TestCase):
    def test_parallel_continuation(self):
        ir={"flowchart":"Demo","actors":[],"events":[{"type":"ForkEvent","forks":[1,2],"join":3},{"type":"JoinEvent","next":None},{"type":"JoinEvent","next":None},{"type":"JoinEvent","next":4},{"type":"SubFlowEvent","flowchart":"","entrypoint":"End","next":None,"params":[]}],"entries":[{"name":"Root","main_event":0},{"name":"End","main_event":None}]}
        self.assertEqual(entry_context(ir,4),["Root"])
        self.assertEqual(describe(ir,4)["operation"],"Demo/End")
if __name__=="__main__":unittest.main()
