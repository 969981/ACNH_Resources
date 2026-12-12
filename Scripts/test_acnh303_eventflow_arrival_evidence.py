import unittest
from acnh303_eventflow_arrival_evidence import compare_record
class RecordTest(unittest.TestCase):
    def test_short(self):
        a=bytes(24);b=bytearray(a);b[23]=1
        self.assertTrue(compare_record(a,bytes(b)))
        b[0]=1;self.assertFalse(compare_record(a,bytes(b)))
    def test_extended(self):
        a=bytearray(24);a[4]=1;b=bytearray(a);b[23]=1
        self.assertTrue(compare_record(bytes(a),bytes(a)))
        self.assertFalse(compare_record(bytes(a),bytes(b)))
    def test_invalid(self):
        with self.assertRaises(ValueError):compare_record(b"",b"")
if __name__=="__main__":unittest.main()
