import csv, io, json, os, threading, unittest
from unittest.mock import patch
from urllib.request import urlopen,Request
from urllib.error import HTTPError
import app

class Analysis(unittest.TestCase):
    def setUp(self):
        self.rows=json.loads((app.ROOT/'real_source_snapshot.json').read_text())
        keys=patch.dict(os.environ,{'APISH_KEY':'','OPENROUTER_API_KEY':''})
        keys.start()
        self.addCleanup(keys.stop)

    def ask(self,q,previous=None,**opts):
        opts.setdefault("mode","snapshot")
        return app.answer(dict(question=q,previous=previous,**opts))

    def test_scope(self):
        self.assertEqual(self.ask("Show me all retrieved properties in Gurgaon")["matches"],0)
        self.assertEqual(app.city_name("Gurugram"),"gurgaon")
        r=self.ask("Find the largest 3 BHK in Pune under 2 crore")
        self.assertEqual(r['results'][0]['area'],1216)
        self.assertEqual(self.ask('under 182 lakh',r['plan'])['matches'],0)
        self.assertEqual(self.ask('up to 1,82,00,000',r['plan'])['matches'],1)

    def test_followups(self):
        r=self.ask("Compare the top five properties in Mumbai")
        self.assertEqual(r['plan']['action'],'compare')
        r=self.ask('Now show only ready-to-move properties',r['plan'])
        self.assertTrue(r['plan']['ready'])
        self.assertEqual(r['matches'],2)
        r=self.ask('Show average and median price per square foot by locality',r['plan'])
        self.assertIn('median ₹51,612.90',r['answer'])
        r=self.ask('Which properties provide maximum space for my budget?',r['plan'])
        self.assertEqual(r['results'][0]['area'],860)
        self.assertIn('Runner-up',self.ask('Explain why the selected property ranks first',r['plan'])['answer'])
        self.assertEqual(self.ask('Which property is more expensive overall but cheaper per square foot?')['results'],[])

    def test_import(self):
        row=self.rows[0]
        buf=io.StringIO()
        writer=csv.DictWriter(buf,fieldnames=row)
        writer.writeheader()
        writer.writerows([dict(row,price='₹4 Cr'),row])
        r=self.ask('Mumbai',mode='import',imported=buf.getvalue())
        self.assertEqual((r['matches'],r['excluded']),(1,1))
        self.assertEqual(app.money('1.82 crore'),app.money('182 lakh'))
        for change in [dict(url='https://99acres.com/'),dict(price=None),dict(price='NaN'),dict(price_max=10),dict(carpet_sqft=0),dict(price={'min':1,'max':2})]:
            self.assertFalse(self.ask('Mumbai',mode='import',imported=[dict(row,**change)])['matches'])
        self.assertFalse(self.ask('super built-up Mumbai')['matches'])

    def test_pagination(self):
        with patch.object(app,'http_json',side_effect=[dict(results=self.rows[:1],next_page=2),dict(results=self.rows[:2])]) as call:
            rows,meta=app.fetch(app.DEFAULT_PLAN,'',2)
            self.assertIn("page=2",call.call_args.args[0])
            self.assertTrue(meta["complete"])
            self.assertEqual(len(app.query_rows(rows,app.DEFAULT_PLAN,'import')[0]),2)
        with patch.object(app,'http_json',side_effect=[dict(results=self.rows,next_page=2),app.UserError('timeout')]):
            self.assertIn('Partial',app.fetch(app.DEFAULT_PLAN,'',2)[1]['warning'])

    def test_planner_dispatch(self):
        with patch.object(app,'http_json',return_value={'choices':[{'message':{'tool_calls':[{'function':{'name':'search_and_analyze','arguments':'{"action":"stats"}'}}]}}]}):
            self.assertEqual(app.plan("summarize neighborhoods",{},'test')[0]['action'],'stats')

    def test_http(self):
        with app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                url='http://127.0.0.1:'+str(server.server_port)
                with urlopen(url) as page: self.assertIn(b'PropertyLens',page.read())
                def post(mode):
                    data=json.dumps(dict(mode=mode,question='Mumbai')).encode()
                    with urlopen(Request(url+'/chat',data=data,headers={"Content-Type":"application/json"})) as response:return json.load(response)
                self.assertEqual(post('snapshot')['matches'],2)
                for mode in ['live','bad','import']:
                    with self.assertRaises(HTTPError) as err:post(mode)
                    self.assertEqual(err.exception.code,400)
            finally:server.shutdown()

    def test_live_request_shape(self):
        q="Find a property in Pune which has a higher total price and larger area than another property but has a cheaper price per square foot."
        plan=app.rules(q,app.DEFAULT_PLAN)
        self.assertEqual(plan['action'],'pair')
        with patch.object(app,'http_json',side_effect=[dict(results=[],next_page=3,total_pages=6),dict(results=[],next_page=4,total_pages=6),dict(results=[],next_page=5,total_pages=6)]) as call:
            rows,meta=app.fetch(plan,'',10)
            self.assertEqual(call.call_args_list[0].args[0],'https://api.api.sh/99acres/v1/search?city=pune')
            self.assertTrue(call.call_args_list[1].args[0].endswith('page=3'))
            self.assertEqual(meta['pages'],3)
            self.assertFalse(meta['complete'])

    def test_selected_pair(self):
        r=self.ask("Compare selected properties in Mumbai",selected=[x['id'] for x in self.rows[:2]])
        self.assertIn("First minus second",r["answer"])
        self.assertIn("-85.00 sq ft",r["answer"])
        self.assertEqual(len(r["results"]),2)

    def test_shown_followups(self):
        r=self.ask("Show properties in Mumbai")
        plan=r["plan"]
        plan["shown"].reverse()
        pair=self.ask("Compare the first two properties.",plan)
        self.assertEqual(pair["plan"]["shown"],plan["shown"])
        stats=self.ask("What is the average price of these properties?",pair["plan"])
        self.assertEqual(stats["matches"],2)
        self.assertEqual(stats["answer"].count("46,500,000.00"),2)
        similar=self.ask("Show me similar properties in another locality.",stats["plan"])
        self.assertEqual(similar["matches"],1)
        self.assertEqual(similar["plan"]["city"],"Mumbai")
