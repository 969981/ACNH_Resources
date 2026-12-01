import unittest
from acnh303_eventflow_player_transition import unsigned_store,add_immediate
class TransitionTest(unittest.TestCase):
    def test_offsets(self):
        self.assertEqual(unsigned_store(0xb9000000|((0xd68//4)<<10)|8<<5|9),{"offset":0xd68,"width":4,"base_register":8,"value_register":9})
        self.assertEqual(unsigned_store(0xf9000000|((0xd68//8)<<10)|8<<5|31)["offset"],0xd68)
        self.assertIsNone(unsigned_store(0xb9400000))
        self.assertEqual(add_immediate(0x91000000|(0xd68<<10)),0xd68)
        self.assertEqual(add_immediate(0x91400400),0x1000)
        self.assertIsNone(add_immediate(0xd1000000))
if __name__=="__main__":unittest.main()
