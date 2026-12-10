import unittest
from acnh303_eventflow_roundtrip import signatures,compare
class RoundtripTest(unittest.TestCase):
    def test_names(self):
        g={"events":[{"type":"ActionEvent","index":0,"action":"EventFlowActionTest","params":{"x":"hello"}}]}
        raw=[{"owner":"ActionEvent","index":0,"key":"x","type":"String"}]
        rows,omitted=signatures(g,raw)
        self.assertEqual(rows[0][:4],["Action","Test","x:str",""])
        self.assertEqual(omitted,[])
    def test_tag_difference(self):
        g={"events":[{"type":"ActionEvent","index":0,"actor":"A","action":"EventFlowActionTest","params":{"x":"v"},"next":None}],"entrypoints":[{"name":"Root","main_event":0}]}
        a=[{"owner":"ActionEvent","index":0,"key":"x","tag":0,"value":"v"}]
        b=[{**a[0],"tag":5}]
        self.assertTrue(compare(g,a,g,a)["equal"])
        self.assertFalse(compare(g,a,g,b)["equal"])
if __name__=="__main__":unittest.main()
