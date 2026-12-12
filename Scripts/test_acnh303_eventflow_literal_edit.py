import unittest
from acnh303_eventflow_literal_edit import groups_for,shifted
class EditTest(unittest.TestCase):
    def test_groups(self):
        self.assertEqual(groups_for([8,16,256,264]),[[8,0x80000003],[264,1]])
    def test_shift(self):
        self.assertEqual(shifted(0,100,110,16),0)
        self.assertEqual(shifted(100,100,110,16),100)
        self.assertEqual(shifted(110,100,110,16),126)
        with self.assertRaises(ValueError):shifted(105,100,110,16)
if __name__=="__main__":unittest.main()
