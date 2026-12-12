import unittest
from acnh303_eventflow_native_step import targets,BASE
class StepTest(unittest.TestCase):
    def test_targets(self):
        self.assertEqual(targets(bytes(range(7))),[BASE+4*i for i in range(7)])
        with self.assertRaises(ValueError):targets(b"")
if __name__=="__main__":unittest.main()
