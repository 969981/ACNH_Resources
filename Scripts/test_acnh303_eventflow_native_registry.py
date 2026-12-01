import unittest
from acnh303_eventflow_native_registry import join_record
class RegistryTest(unittest.TestCase):
    def test_join(self):
        a={"record_rva":16,"hash":"ABCDEF01","constructor_rva":32}
        b={"kind":"query","hash":"abcdef01","constructor_rva":32}
        self.assertEqual(join_record("query",a,{16:b}),b)
        self.assertIsNone(join_record("query",a,{}))
        for v in (dict(b,kind="action"),dict(b,hash="1"),dict(b,constructor_rva=36)):
            with self.assertRaises(ValueError):join_record("query",a,{16:v})
if __name__=="__main__":unittest.main()
