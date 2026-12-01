import unittest,struct
from acnh303_eventflow_stage_fader import stage_targets,BASE,fader_completes,controller_case
class StageFaderTest(unittest.TestCase):
    def test_table(self):
        self.assertEqual(stage_targets(struct.pack("<40H",*range(40))),[BASE+4*i for i in range(40)])
        with self.assertRaises(ValueError):stage_targets(b"")
    def test_fader(self):
        self.assertTrue(fader_completes(False,False,99))
        self.assertTrue(fader_completes(True,False,99))
        self.assertTrue(fader_completes(True,True,1))
        self.assertFalse(fader_completes(True,True,2))
    def test_controller(self):
        self.assertEqual(controller_case(False,1),1)
        self.assertEqual(controller_case(True,0),1)
        self.assertEqual(controller_case(True,1),0)
if __name__=="__main__":unittest.main()
