import unittest
from acnh303_eventflow_container_edit import pascal,key
class ContainerTest(unittest.TestCase):
    def test_utf8(self):
        self.assertEqual(pascal("中"),b"\x03\x00"+ "中".encode()+b"\0")
        with self.assertRaises(ValueError):pascal("a\0b")
    def test_key(self):
        self.assertEqual(key("Count"),"Count")
        with self.assertRaises(ValueError):key("")
if __name__=="__main__":unittest.main()
