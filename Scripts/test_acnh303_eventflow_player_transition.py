import unittest
from acnh303_eventflow_player_transition import unsigned_store,add_immediate,argument_evidence
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
class TransitionTest(unittest.TestCase):
    def test_offsets(self):
        self.assertEqual(unsigned_store(0xb9000000|((0xd68//4)<<10)|8<<5|9),{"offset":0xd68,"width":4,"base_register":8,"value_register":9})
        self.assertEqual(unsigned_store(0xf9000000|((0xd68//8)<<10)|8<<5|31)["offset"],0xd68)
        self.assertIsNone(unsigned_store(0xb9400000))
        self.assertEqual(add_immediate(0x91000000|(0xd68<<10)),0xd68)
        self.assertEqual(add_immediate(0x91400400),0x1000)
        self.assertIsNone(add_immediate(0xd1000000))
    def test_argument_over_distance(self):
        cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
        # mov w1,#22; 20 nops; b external
        data=bytes.fromhex("c1028052"+"1f2003d5"*20+"00000014")
        ins=[{"rva":i.address,"bytes":bytes(i.bytes).hex(),"op":i.mnemonic+" "+i.op_str} for i in cs.disasm(data,0)]
        cfg={"instructions":ins,"edges":[[i["rva"],i["rva"]+4] for i in ins[:-1]]}
        v=argument_evidence(cfg,84,cs)
        self.assertEqual(v["values"],[22]);self.assertEqual(v["unknown"],0)
    def test_call_clobber(self):
        cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
        data=bytes.fromhex("c10280520000009400000014")
        ins=[{"rva":i.address,"bytes":bytes(i.bytes).hex(),"op":i.mnemonic+" "+i.op_str} for i in cs.disasm(data,0)]
        cfg={"instructions":ins,"edges":[[0,4],[4,8]]}
        v=argument_evidence(cfg,8,cs)
        self.assertEqual(v["values"],[]);self.assertEqual(v["unknown"],1)
if __name__=="__main__":unittest.main()
