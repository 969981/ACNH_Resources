import unittest
from acnh303_eventflow_independent_node import normalize_params,shape,declarations,parallel_indices
class IndependentNodeTest(unittest.TestCase):
    def test_tags(self):
        p=normalize_params([{"key":"A","tag":0,"value":"arg"},{"key":"B","tag":3,"value":True},{"key":"C","tag":12,"value":{"name":"Actor","sub_name":""}}])
        self.assertEqual(shape(p),(("A",0),("B",3),("C",12)))
        self.assertEqual(p[1]["bits"].hex(),"01000080")
    def test_reject(self):
        for ps in ([{"key":"A","tag":2,"value":True}],[{"key":"A","tag":9,"value":[]}],[{"key":"A","tag":5,"value":"a\0b"}],[{"key":"A","tag":2,"value":1}]*2):
            with self.assertRaises(ValueError):normalize_params(ps)
    def test_declarations(self):
        a={"actions":["A"],"queries":["Q"]}
        self.assertEqual(declarations(a,"action"),["A"])
        self.assertEqual(declarations(a,"query"),["Q"])
    def test_parallel_indices(self):
        kinds=["ActionEvent","ForkEvent","JoinEvent"]
        self.assertEqual(parallel_indices({"join":2,"forks":[0]},kinds,1),(2,[0]))
        for op in ({"join":0,"forks":[0]},{"join":2,"forks":[]},{"join":2,"forks":[1]},{"join":2,"forks":[3]}):
            with self.assertRaises(ValueError):parallel_indices(op,kinds,1)
if __name__=="__main__":unittest.main()
