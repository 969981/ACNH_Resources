import unittest
from acnh303_eventflow_database import local_reach, targets

class GraphTest(unittest.TestCase):
    def test_cycle(self):
        nodes=[{"type":"ActionEvent","next":1},{"type":"SwitchEvent","cases":[{"value":0,"target":0},{"value":1,"target":2}]},{"type":"JoinEvent","next":None}]
        self.assertEqual(local_reach(nodes,0),{0,1,2})
        self.assertEqual(local_reach(nodes,None),set())
    def test_fork_join_reference_not_execution(self):
        nodes=[{"type":"ForkEvent","forks":[1,2],"join":3},{"type":"ActionEvent","next":None},{"type":"ActionEvent","next":None},{"type":"JoinEvent","next":None}]
        self.assertEqual(local_reach(nodes,0),{0,1,2})
        self.assertEqual(targets(nodes[0])[-1],("join-reference","",3))
    def test_invalid_target(self):
        with self.assertRaises(ValueError):
            local_reach([{"type":"ActionEvent","next":9}],0)

if __name__=="__main__": unittest.main()
