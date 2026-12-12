import unittest
from acnh303_eventflow_resource_overlay import update_order,safe_source
class OverlayTest(unittest.TestCase):
    def test_survivors(self):
        self.assertEqual(update_order(["C","A","B"],["B","D","C"]),["C","B","D"])
        self.assertEqual(update_order(["C","A"],["A","C"]),["C","A"])
        with self.assertRaises(ValueError):update_order(["A","A"],["A"])
    def test_paths(self):
        self.assertEqual(safe_source("Demo.bfevfl"),"Demo.bfevfl")
        for x in ("../Demo.bfevfl","a/b.bfevfl","a\\b.bfevfl","Demo.json"):
            with self.assertRaises(ValueError):safe_source(x)
if __name__=="__main__":unittest.main()
