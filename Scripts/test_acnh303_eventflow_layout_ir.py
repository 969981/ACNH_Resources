import unittest,struct,copy
from acnh303_eventflow_layout_ir import extract,rebuild
class LayoutTest(unittest.TestCase):
    def data(self):
        b=bytearray(96)
        b[:8]=b"BFEVFL\0\0";struct.pack_into("<H",b,8,0x300);struct.pack_into("<H",b,12,0xfeff)
        struct.pack_into("<II",b,24,96,144)
        struct.pack_into("<Q",b,40,72);struct.pack_into("<Q",b,48,0)
        b[72:76]=b"test"
        return bytes(b)+struct.pack("<4sIIIQIIIIII",b"RELT",96,1,0,0,0,96,0,1,40,3)
    def test_roundtrip(self):
        d=self.data();r=extract(d)
        self.assertEqual(r["slots"],[[40,72],[48,0]])
        self.assertEqual(rebuild(r),d)
    def test_missing_slot(self):
        r=extract(self.data());r["slots"].pop()
        with self.assertRaises(ValueError):rebuild(r)
    def test_overlap(self):
        r=extract(self.data());r["spans"].append(r["spans"][0])
        with self.assertRaises(ValueError):rebuild(r)
if __name__=="__main__":unittest.main()
