import unittest
from acnh303_eventflow_parallel_audit import reachable_subflows,analyze
from acnh303_eventflow_edge_editor import subflows
class ParallelTest(unittest.TestCase):
    def test_join_continuation(self):
        es=[{"type":"ForkEvent","forks":[1,2],"join":3},{"type":"ActionEvent","next":None},{"type":"ActionEvent","next":None},{"type":"JoinEvent","next":4},{"type":"SubFlowEvent","next":None}]
        self.assertEqual(reachable_subflows(es,0,False),set())
        self.assertEqual(reachable_subflows(es,0),{4})
        self.assertEqual(subflows({"events":es},0),{4})
        counts,_,_=analyze({"events":es,"entries":[{"name":"Root","main_event":0,"subflows":[4]}]})
        self.assertEqual(counts["join_inclusive_exact"],1);self.assertEqual(counts["branches_reach_join"],0)
        self.assertEqual(counts["branches_with_terminal"],2)
    def test_nested_and_cycle(self):
        es=[{"type":"ForkEvent","forks":[1],"join":5},{"type":"ForkEvent","forks":[2],"join":3},{"type":"ActionEvent","next":None},{"type":"JoinEvent","next":4},{"type":"SubFlowEvent","next":None},{"type":"JoinEvent","next":6},{"type":"SubFlowEvent","next":0}]
        self.assertEqual(reachable_subflows(es,0),{4,6})
        self.assertEqual(subflows({"events":es},0),{4,6})
if __name__=="__main__":unittest.main()
