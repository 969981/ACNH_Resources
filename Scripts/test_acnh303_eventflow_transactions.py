import unittest,struct
from acnh303_eventflow_transactions import scalar_bytes,scalar_value,exact_json
class TransactionTest(unittest.TestCase):
    def test_int(self):
        for v in (-2**31,0,2**31-1):self.assertEqual(scalar_value(2,scalar_bytes(2,v)),v)
        with self.assertRaises(ValueError):scalar_bytes(2,True)
        with self.assertRaises(ValueError):scalar_bytes(2,2**31)
    def test_bool(self):
        self.assertEqual(scalar_bytes(3,True),bytes.fromhex("01000080"))
        self.assertFalse(scalar_value(3,bytes(4)))
        self.assertTrue(scalar_value(3,struct.pack("<I",1)))
        with self.assertRaises(ValueError):scalar_bytes(3,1)
    def test_float(self):
        self.assertEqual(scalar_bytes(4,-0.0),bytes.fromhex("00000080"))
        self.assertEqual(scalar_value(4,scalar_bytes(4,1.25)),1.25)
        with self.assertRaises(ValueError):scalar_bytes(4,float("nan"))
        self.assertFalse(exact_json(True,1))
        self.assertFalse(exact_json(-0.0,0.0))
if __name__=="__main__":unittest.main()
