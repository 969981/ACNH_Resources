import unittest
from acnh303_eventflow_independent_node import normalize_params,shape
class IndependentNodeTest(unittest.TestCase):
    def test_tags(self):
        p=normalize_params([{"key":"A","tag":0,"value":"arg"},{"key":"B","tag":3,"value":True},{"key":"C","tag":12,"value":{"name":"Actor","sub_name":""}}])
        self.assertEqual(shape(p),(("A",0),("B",3),("C",12)))
        self.assertEqual(p[1]["bits"].hex(),"01000080")
    def test_reject(self):
        for ps in ([{"key":"A","tag":2,"value":True}],[{"key":"A","tag":9,"value":[]}],[{"key":"A","tag":5,"value":"a\0b"}],[{"key":"A","tag":2,"value":1}]*2):
            with self.assertRaises(ValueError):normalize_params(ps)
if __name__=="__main__":unittest.main()
