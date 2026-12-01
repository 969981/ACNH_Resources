import unittest
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from acnh303_eventflow_native_focus import walk
class FocusTest(unittest.TestCase):
    def test_return_does_not_decode_neighbor(self):
        cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
        data=bytes.fromhex("c0035fd6"+"20008052"+"c0035fd6")
        f=walk(0,lambda a,n:data[a:a+n] if 0<=a<len(data) else None,cs,{0,4})
        self.assertTrue(f["single_ret"]);self.assertEqual(len(f["instructions"]),1)
    def test_branch_and_return(self):
        cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
        data=bytes.fromhex("02000014"+"20008052"+"c0035fd6")
        f=walk(0,lambda a,n:data[a:a+n] if 0<=a<len(data) else None,cs,{0})
        self.assertEqual([x["rva"] for x in f["instructions"]],[0,8])
if __name__=="__main__":unittest.main()
