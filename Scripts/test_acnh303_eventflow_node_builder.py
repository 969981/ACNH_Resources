import unittest
from acnh303_eventflow_node_builder import index16
class NodeBuilderTest(unittest.TestCase):
    def test_index(self):
        self.assertEqual(index16(0,2),0)
        self.assertEqual(index16(None,2,True),65535)
        for x in (-1,2,True,None):
            with self.assertRaises(ValueError):index16(x,2)
if __name__=="__main__":unittest.main()
