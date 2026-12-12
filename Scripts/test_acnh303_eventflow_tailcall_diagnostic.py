import unittest
from acnh303_eventflow_tailcall_diagnostic import eligible,index_audit
class TailCallTest(unittest.TestCase):
    def test_guard(self):
        n={"type":"SubFlowEvent","flowchart":"","entrypoint":"X","params":{},"next":None}
        self.assertEqual(eligible(n,{"X":0},set()),0)
        for update in ({"next":1},{"params":{"x":1}},{"flowchart":"Other"}):
            self.assertIsNone(eligible({**n,**update},{"X":0},set()))
        self.assertIsNone(eligible(n,{"X":0},{"X"}))
    def test_index(self):
        g={"events":[{"type":"SubFlowEvent","next":None}],"entrypoints":[{"name":"Root","main_event":0}]}
        self.assertEqual(index_audit(g,{"entries":{"Root":{"subflow_indices":[0]}}})["exact"],1)
        self.assertEqual(index_audit(g,{"entries":{"Root":{"subflow_indices":[]}}})["missing_indices"],1)
if __name__=="__main__":unittest.main()
