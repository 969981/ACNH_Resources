import struct
import tempfile
import unittest
from pathlib import Path
from resource_upgrade_records import diff_records
from resource_upgrade_msbt import inspect_msbt, compare_msbt
from acnh_formats import FormatError


def table(rows):
    h=bytearray(28)
    struct.pack_into("<IIH",h,0,len(rows),12,2)
    h[12:16]=b"VSCB"
    return bytes(h)+struct.pack("<IIII",1,4,2,8)+b"".join(struct.pack("<III",i,k,v) for i,(k,v) in enumerate(rows))


def msbt(labels, texts):
    def section(tag, data):
        b=tag+struct.pack("<I",len(data))+bytes(8)+data
        return b+bytes((-len(b))%16)
    lbl=struct.pack("<III",1,len(labels),12)
    for name,idx in labels:
        n=name.encode()
        lbl+=bytes([len(n)])+n+struct.pack("<I",idx)
    offset=4+4*len(texts)
    txt=struct.pack("<I",len(texts))
    for t in texts:
        txt+=struct.pack("<I",offset)
        offset+=len(t)
    txt+=b"".join(texts)
    h=bytearray(32)
    h[:8]=b"MsgStdBn"
    h[8:10]=b"\xff\xfe"
    struct.pack_into("<H",h,14,2)
    return bytes(h)+section(b"LBL1",lbl)+section(b"TXT2",txt)


class RecordTests(unittest.TestCase):
    def pair(self,a,b,key="00000001"):
        with tempfile.TemporaryDirectory() as tmp:
            x,y=Path(tmp)/"a.bcsv",Path(tmp)/"b.bcsv"
            x.write_bytes(table(a));y.write_bytes(table(b))
            return diff_records(x,y,key)

    def test_add_remove_update(self):
        r=self.pair([(1,3),(2,4)],[(2,5),(3,6)])
        self.assertEqual(r["added_ids"],[3])
        self.assertEqual(r["removed_ids"],[1])
        self.assertEqual(r["changed"]["2"]["fields"]["00000002"]["new_hex"],"05000000")

    def test_reorder(self):
        r=self.pair([(1,3),(2,4)],[(2,4),(1,3)])
        self.assertEqual(r["counts"]["changed"],0)
        self.assertEqual(r["reordered_ids"],[1,2])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            self.pair([(1,3),(1,4)],[(1,3)])

    def test_missing_key(self):
        with self.assertRaises(ValueError):
            self.pair([(1,3)],[(1,3)],"FFFFFFFF")


class MsbtTests(unittest.TestCase):
    def test_aliases_and_reorder(self):
        a=inspect_msbt(msbt([("a",0),("alias",0),("b",1)],[b"A\0",b"B\0"]))
        b=inspect_msbt(msbt([("a",1),("alias",1),("b",0)],[b"B\0",b"A\0"]))
        r=compare_msbt(a,b)
        self.assertEqual(r["raw_span_changed"],{})
        self.assertEqual(r["index_moved"],["a","alias","b"])

    def test_control_bytes(self):
        a=inspect_msbt(msbt([("a",0)],[b"A\x0e\x01\0"]))
        b=inspect_msbt(msbt([("a",0)],[b"A\x0e\x02\0"]))
        self.assertIn("a",compare_msbt(a,b)["raw_span_changed"])

    def test_add_remove(self):
        a=inspect_msbt(msbt([("a",0)],[b"A\0"]))
        b=inspect_msbt(msbt([("b",0)],[b"A\0"]))
        r=compare_msbt(a,b)
        self.assertEqual(r["added_labels"],["b"])
        self.assertEqual(r["removed_labels"],["a"])

    def test_duplicate_label(self):
        with self.assertRaises(FormatError):
            inspect_msbt(msbt([("a",0),("a",0)],[b"A\0"]))

    def test_bad_index(self):
        with self.assertRaises(FormatError):
            inspect_msbt(msbt([("a",2)],[b"A\0"]))

    def test_unlabelled(self):
        a=inspect_msbt(msbt([], [b"A\0"]))
        b=inspect_msbt(msbt([], [b"B\0"]))
        self.assertTrue(compare_msbt(a,b)["unlabelled_changed"])
