import unittest
from acnh303_eventflow_scene_move import scene_case,demo_completion
class SceneMoveTest(unittest.TestCase):
    def test_bit_and_fallback(self):
        t=[0]*256;t[0]=8;t[7]=1<<32
        self.assertEqual(scene_case(-1,3,t),1)
        self.assertEqual(scene_case(-2,3,t),0)
        self.assertEqual(scene_case(256,3,t),0)
        self.assertEqual(scene_case(7,32,t),0)
        self.assertEqual(scene_case(7,3,t),1)
    def test_demo(self):
        for i in range(329):
            self.assertEqual(demo_completion(True,7,7,i),15<=i<=19)
        self.assertFalse(demo_completion(False,7,7,15))
        self.assertFalse(demo_completion(True,7,8,15))
if __name__=="__main__":unittest.main()
