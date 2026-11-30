import hashlib
import struct
import tempfile
import unittest
from pathlib import Path
from resource_upgrade_inventory import FAMILIES, SUFFIX, scan, diff, load
from resource_upgrade_bcsv import inspect, compare, compare_roots
from acnh_formats import FormatError


def vscb(fields=((1, 4), (2, 8)), size=12, rows=1, value=0):
    header = bytearray(28)
    struct.pack_into("<IIH", header, 0, rows, size, len(fields))
    header[12:16] = b"VSCB"
    return bytes(header) + b"".join(struct.pack("<II", *f) for f in fields) + bytes([value]) * (size * rows)


def put(root, path, data):
    p = root / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def populate(root):
    put(root, "Bcsv/ItemParam.bcsv", vscb())
    put(root, "Message/String_CNzh.sarc.zs", b"message")
    for family in FAMILIES:
        put(root, "Model/Layout_" + family + "_test" + SUFFIX, b"image")


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = Path(self.tmp.name) / "old"
        self.b = Path(self.tmp.name) / "new"
        populate(self.a)
        populate(self.b)

    def test_relocation_and_hash(self):
        a, b = scan(self.a, "old"), scan(self.b, "new")
        self.assertEqual(a["files"], b["files"])
        self.assertEqual(a["files"]["Message/String_CNzh.sarc.zs"]["sha256"],
                         hashlib.sha256(b"message").hexdigest())
        self.assertEqual(diff(a, b)["counts"]["unchanged"], 7)

    def test_add_remove_change_same_size(self):
        put(self.b, "Message/String_CNzh.sarc.zs", b"changed")
        put(self.b, "Message/String_JPja.sarc.zs", b"new")
        put(self.a, "Bcsv/Removed.bcsv", vscb())
        r = diff(scan(self.a, "old"), scan(self.b, "new"))
        self.assertEqual(r["counts"], {"added": 1, "removed": 1, "changed": 1, "unchanged": 6})

    def test_unrelated_files_excluded(self):
        put(self.a, "Model/Furniture.zs", b"x")
        self.assertEqual(len(scan(self.a, "old")["files"]), 7)

    def test_missing_directory(self):
        (self.a / "Message/String_CNzh.sarc.zs").unlink()
        (self.a / "Message").rmdir()
        with self.assertRaises(ValueError):
            scan(self.a, "old")

    def test_empty_family(self):
        (self.a / ("Model/Layout_NpcIcon_test" + SUFFIX)).unlink()
        with self.assertRaises(ValueError):
            scan(self.a, "old")

    def test_wrong_manifest(self):
        p = put(self.a, "bad.json", b'{"schema": 9, "files": {}}')
        with self.assertRaises(ValueError):
            load(p)


class BcsvTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = Path(self.tmp.name) / "old"
        self.b = Path(self.tmp.name) / "new"

    def pair(self, a, b):
        return compare(inspect(put(self.a, "Bcsv/T.bcsv", a)),
                       inspect(put(self.b, "Bcsv/T.bcsv", b)))

    def test_unchanged(self):
        self.assertEqual(self.pair(vscb(), vscb())["status"], "unchanged")

    def test_content_only(self):
        self.assertEqual(self.pair(vscb(), vscb(value=1))["status"], "content_changed")

    def test_row_count_only(self):
        r = self.pair(vscb(), vscb(rows=2))
        self.assertEqual(r["status"], "content_changed")
        self.assertEqual(r["header_changes"]["row_count"], {"old": 1, "new": 2})

    def test_field_added_removed(self):
        r = self.pair(vscb(), vscb(fields=((1, 4), (3, 8))))
        self.assertEqual(r["status"], "schema_changed")
        self.assertEqual(r["added_fields"], ["00000003"])
        self.assertEqual(r["removed_fields"], ["00000002"])

    def test_offset_width_change(self):
        r = self.pair(vscb(), vscb(fields=((1, 4), (2, 6))))
        self.assertEqual(r["changed_fields"]["00000001"]["new"]["width_hint"], 2)
        self.assertEqual(r["changed_fields"]["00000002"]["new"]["offset"], 6)

    def test_order_change(self):
        r = self.pair(vscb(), vscb(fields=((2, 8), (1, 4))))
        self.assertEqual(r["status"], "schema_changed")
        self.assertEqual(r["changed_fields"]["00000001"]["new"]["order"], 1)

    def test_row_size_change(self):
        self.assertEqual(self.pair(vscb(), vscb(size=16))["status"], "schema_changed")

    def test_bad_magic(self):
        with self.assertRaises(FormatError):
            inspect(put(self.a, "bad.bcsv", b"x"*40))

    def test_truncated(self):
        with self.assertRaises(FormatError):
            inspect(put(self.a, "bad.bcsv", vscb()[:-1]))

    def test_bad_offset(self):
        with self.assertRaises(FormatError):
            inspect(put(self.a, "bad.bcsv", vscb(fields=((1, 12),))))

    def test_duplicate_hash(self):
        with self.assertRaises(FormatError):
            inspect(put(self.a, "bad.bcsv", vscb(fields=((1, 4), (1, 8)))))

    def test_table_add_remove(self):
        put(self.a, "Bcsv/Old.bcsv", vscb())
        put(self.b, "Bcsv/New.bcsv", vscb())
        r = compare_roots(self.a, self.b)
        self.assertIn("Bcsv/Old.bcsv", r["removed_tables"])
        self.assertIn("Bcsv/New.bcsv", r["added_tables"])


if __name__ == "__main__":
    unittest.main()
