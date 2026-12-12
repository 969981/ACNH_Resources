import unittest
from acnh303_eventflow_actor_builder import checked_names
class ActorBuilderTest(unittest.TestCase):
    def test_observed(self):
        c={"actors":{"Actor":{"actions":["A","B"],"queries":["Q"]}}}
        self.assertEqual(checked_names(c,"Actor","actions",["B"],["A"]),["B"])
        for v in (["A"],["X"],["B","B"]):
            with self.assertRaises(ValueError):checked_names(c,"Actor","actions",v,["A"])
if __name__=="__main__":unittest.main()
