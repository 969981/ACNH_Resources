import unittest
from acnh303_eventflow_product import byml,order,product_tree,unpack_product
from acnh_formats import parse_byml
class ProductTest(unittest.TestCase):
    def test_roundtrip(self):
        x={"A":{"Root":{"subfile":["B","C"]},"Empty":[]},"B":{"Root":[]},"C":{"Root":[]}}
        self.assertEqual(parse_byml(byml(x))["root"],x)
        self.assertEqual(product_tree(unpack_product(x)),x)
        bind={"ActionBindData":[{"Key":"A","Value":"B"},{"Key":"A","Value":"B"}],"QueryBindData":[]}
        self.assertEqual(parse_byml(byml(bind))["root"],bind)
        with self.assertRaises(ValueError):byml({"invalid":123})
    def test_order_cycle(self):
        a=("A","Root");b=("B","Root");c=("C","Root");d=("D","Root")
        edges={a:[b,c],b:[d],c:[a],d:[]}
        self.assertEqual(order(edges,a,"direct"),["B","C"])
        self.assertEqual(order(edges,a,"dfs"),["B","D","C"])
        self.assertEqual(order(edges,a,"bfs"),["B","C","D"])
        self.assertEqual(order(edges,a,"direct_first"),["B","C","D"])
if __name__=="__main__":unittest.main()
