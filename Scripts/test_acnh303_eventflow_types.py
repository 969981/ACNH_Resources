import csv, json, sqlite3, tempfile, unittest
from pathlib import Path
from acnh303_eventflow_types import observe, tag

class TypesTest(unittest.TestCase):
    def test_types(self):
        self.assertEqual(tag(True),"bool")
        self.assertEqual(tag(1),"int")
        self.assertEqual(tag(1.0),"float")
        self.assertEqual(tag({"name":"x","sub_name":"y"}),"actor_candidate")
    def test_candidate(self):
        db=sqlite3.connect(":memory:")
        db.executescript("CREATE TABLE node(kind,operation,actor,flow,idx,params_json,raw_json); CREATE TABLE declaration(kind,name); CREATE TABLE dependency_audit(flow,entry,declared_json,transitive_json,extra_json);")
        for i,(n,p) in enumerate([("A",{"x":1}),("A",{"x":2}),("B",{"x":True}),("B",{"x":1}),("C",{"x":"str"}),("D",{}),("D",{"x":1})]):
            db.execute("INSERT INTO node VALUES(?,?,?,?,?,?,?)",("action",n,"Actor","F",i,json.dumps(p),"{}"))
        db.execute("INSERT INTO node VALUES(?,?,?,?,?,?,?)",("query","Q","Actor","F",9,"{}",'{"cases":[{"value":0},{"value":3}]}'))
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)
            observe(db,out)
            with (out/"functions.candidate.csv").open() as f: rows={r["Name"]:r for r in csv.DictReader(f)}
            self.assertEqual(set(rows),{"A","Q"})
            self.assertEqual(rows["A"]["Parameters"],"x:int")
            self.assertEqual(rows["Q"]["Return"],"int4")
        db.close()
if __name__=="__main__": unittest.main()
