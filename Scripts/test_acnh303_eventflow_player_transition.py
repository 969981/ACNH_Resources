import unittest
from acnh303_eventflow_player_transition import unsigned_store,add_immediate,argument_evidence,anchored_stack_argument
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
    def test_original_stack_tail(self):
        cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
        first=0x22baaac;last=0x22bab50
        data=bytes.fromhex("c8028052a8c31fb8a8c35fb81f210571c8040054082c83526802088b092946a969620cf9093940f96a660cf90af14079696a0cf96ab23179092944a969520cf96a560cf9092945a9695a0cf96a5e0cf9092942a969420cf96a460cf9092943a9694a0cf96a4e0cf9092940a969320cf9092141a96a360cf9683e0cf9683a40f9693a0cf9a1c35fb8f44f43a9f65742a909e10991fd7b41a91f0100f1e003899aff03019184016c14")
        ins=[{"rva":i.address,"bytes":bytes(i.bytes).hex(),"op":i.mnemonic+" "+i.op_str} for i in cs.disasm(data,first)]
        cfg={"instructions":ins,"edges":[[a,a+4] for a in range(first,last,4)]+[[last,0x3dbb160],[0x22baabc,0x22bab54]]}
        self.assertEqual(anchored_stack_argument(cfg,lambda a,n:data if a==first and n==len(data) else None)["values"],[22])
        cfg["edges"].append([first,0x22bab30])
        with self.assertRaises(ValueError):anchored_stack_argument(cfg,lambda a,n:data)
if __name__=="__main__":unittest.main()
