import unittest,struct
from acnh303_eventflow_raw_types import Reader
class RawTest(unittest.TestCase):
    def test_null(self):
        self.assertEqual(Reader(b"").container(0),[])
    def test_distinct_tags(self):
        # Container at 8, dictionary at 40, key at 80, item at 96.
        b=bytearray(160); b[8]=1
        struct.pack_into("<H",b,10,1);struct.pack_into("<Q",b,16,40);struct.pack_into("<Q",b,24,96)
        b[40:44]=b"DIC ";struct.pack_into("<I",b,44,1);struct.pack_into("<Q",b,72,80)
        struct.pack_into("<H",b,80,1);b[82]=ord("x")
        struct.pack_into("<H",b,98,1);struct.pack_into("<Q",b,112,128)
        struct.pack_into("<H",b,128,3);b[130:133]=b"abc"
        for tag in (0,5):
            b[96]=tag
            r=Reader(bytes(b)).container(8)[0]
            self.assertEqual(r["tag"],tag);self.assertEqual(r["value"],"abc")
        b[96]=3;struct.pack_into("<I",b,112,0x80000001)
        r=Reader(bytes(b)).container(8)[0]
        self.assertIs(r["value"],True);self.assertEqual(r["payload_hex"],"01000080")
    def test_bounds(self):
        with self.assertRaises(ValueError): Reader(b"x").container(9)
if __name__=="__main__":unittest.main()
