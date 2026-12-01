import unittest
from acnh303_eventflow_dic import build,lookup,serialize
class DicTest(unittest.TestCase):
    def test_empty(self):
        ns=build([])
        self.assertEqual(lookup(ns,""),0)
        self.assertIsNone(lookup(ns,"absent"))
    def test_insertion(self):
        names=["Root","RootA","Action","SubFlow","村民","EntryPoint"]
        ns=build(names)
        for i,k in enumerate(names,1):self.assertEqual(lookup(ns,k),i)
        self.assertEqual(lookup(ns,""),0)
        self.assertIsNone(lookup(ns,"RootB"))
        b=serialize(ns,{"":100,**{k:200+i*32 for i,k in enumerate(names)}})
        self.assertEqual(len(b),8+16*len(ns))
    def test_duplicate(self):
        with self.assertRaises(ValueError):build(["a","a"])
if __name__=="__main__":unittest.main()
