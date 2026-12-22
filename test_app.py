import unittest
from unittest.mock import patch
from app import rules,DEFAULT_PLAN,query_rows,answer
class Tests(unittest.TestCase):
    def test_price_vs_rate(self):
        # Test fixtures only; never served as user data.
        rows=[{"id":"a","url":"https://www.99acres.com/a","city":"Mumbai","title":"A","purpose":"sale","price":6000000,"carpet_sqft":600},{"id":"b","url":"https://www.99acres.com/b","city":"Mumbai","title":"B","purpose":"sale","price":8000000,"carpet_sqft":1000}]
        r,_=query_rows(rows,DEFAULT_PLAN,"TEST")
        self.assertEqual(r[0]["id"],"b")
        self.assertEqual(r[0]["rate"],8000)
        from app import compare_properties,pareto
        frontier=pareto(r)
        self.assertEqual([x["id"] for x in frontier],["b"])
        pair,msg=compare_properties(r,dict(DEFAULT_PLAN,action="pair"),frontier)
        self.assertEqual([x["id"] for x in pair],["b","a"])
        self.assertIn("2,000.00/sq ft",msg)
        self.assertIn("20.00% savings",msg)
        larger,_=compare_properties(r,dict(DEFAULT_PLAN,action="larger",reference="a"),frontier)
        self.assertEqual(larger,frontier)
        r,_=query_rows(rows,{**DEFAULT_PLAN,"metric":"price"},"TEST")
        self.assertEqual(r[0]["id"],"a")
    def test_intent(self):
        p=rules("Top 3 2 BHK in Mumbai under 6 crore above 800 sqft cheapest per square foot",DEFAULT_PLAN)
        self.assertEqual((p["metric"],p["bedrooms"],p["budget_max"],p["area_min"],p["limit"]),("rate",2,60000000,800,3))
    def test_follow_up(self):
        p=rules("Now largest area",rules("2 BHK in Mumbai under 6 crore",DEFAULT_PLAN))
        self.assertEqual((p["metric"],p["bedrooms"],p["budget_max"]),("area",2,60000000))
    def test_basis_and_invalid(self):
        r,_=query_rows([{"id":"x","url":"https://www.99acres.com/x","city":"Mumbai","price":100,"builtup_sqft":100}],DEFAULT_PLAN,"TEST")
        self.assertEqual(r,[])
    @patch.dict('os.environ',{'OPENROUTER_API_KEY':''})
    def test_real_snapshot(self):
        r=answer({"question":"Find cheapest per square foot 2 BHK Mumbai","mode":"snapshot"})
        self.assertEqual(r["matches"],2)
        self.assertEqual(r["results"][0]["id"],"S80900271")
        self.assertIn("Historical",r["meta"]["mode"])
if __name__=="__main__":unittest.main()
