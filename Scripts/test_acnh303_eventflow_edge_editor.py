import unittest
from acnh303_eventflow_edge_editor import dependency_union,subflows
class EdgeTest(unittest.TestCase):
    def test_union(self):
        self.assertEqual(dependency_union([7,2],{2,4,1}),[7,2,1,4])
        with self.assertRaises(ValueError):dependency_union([2,2],{2})
    def test_cycle(self):
        g={"events":[{"type":"ActionEvent","next":1},{"type":"SubFlowEvent","next":0}]}
        self.assertEqual(subflows(g,0),{1})
        self.assertEqual(subflows(g,None),set())
if __name__=="__main__":unittest.main()
