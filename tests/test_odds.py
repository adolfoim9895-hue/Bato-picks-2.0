"""No invented prices, strict identity checks, and pre-kickoff price freezes."""
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from odds import parse_fixtures,match,enrich,team_key,prices
from history import reconcile
from export_history import export
import zipfile

NOW=datetime(2026,12,8,12,0,tzinfo=timezone.utc)
CSV='''Div,Date,Time,HomeTeam,AwayTeam,B365H,B365D,B365A,AvgH,AvgD,AvgA
D2,09/12/2026,13:00,Hertha,Darmstadt,1.70,3.80,4.60,1.72,3.75,4.51
E1,09/12/2026,15:00,Wolves,Millwall,1.91,3.50,4.10,1.92,3.51,4.12
SP1,09/12/2026,19:00,Barcelona,Villarreal,1.45,4.30,6.60,,,
F1,09/12/2026,19:00,Paris SG,Angers,1.20,6.00,12.00,,,
F1,09/12/2026,19:00,Paris FC,Angers,2.90,3.20,2.50,,,
E0,09/12/2026,19:00,Man United,Arsenal,,,,2.20,3.40,3.30
'''

def pick(league='2. Bundesliga',home='Hertha BSC',away='SV Darmstadt 98',country='Alemania'):
    return {'id':'fd:99','fecha':'2026-12-09T13:00:00+00:00','liga':league,'pais':country,
            'local':home,'visita':away,'probabilidades':{'local':75,'empate':20,'visita':5},'confianza':'media','fuentes':[]}

class OddsTests(unittest.TestCase):
    def test_matches_verified_division_date_and_teams(self):
        rows=parse_fixtures(CSV)
        value=match(pick(),rows,NOW)
        self.assertEqual((value['local'],value['empate'],value['visita']),(1.7,3.8,4.6))
        self.assertEqual(value['casa'],'Bet365')
        self.assertEqual(value['fuente'],'Football-Data.co.uk')
    def test_english_alias_and_avg_fallback(self):
        rows=parse_fixtures(CSV)
        p=pick('Championship','Wolverhampton Wanderers FC','Millwall FC','England')
        self.assertEqual(match(p,rows,NOW)['casa'],'Bet365')
        p=pick('Premier League','Manchester United','Arsenal','England')
        self.assertEqual(match(p,rows,NOW)['casa'],'Media de casas')
    def test_team_collision_not_guessed(self):
        rows=parse_fixtures(CSV)
        p=pick('Ligue 1','Paris Saint-Germain','Angers SCO','France')
        self.assertEqual(match(p,rows,NOW)['local'],1.2) # PSG is matched as PSG
        p=pick('Ligue 1','Paris FC','Angers SCO','France')
        self.assertEqual(match(p,rows,NOW)['local'],2.9)
    def test_league_date_or_country_mismatch_not_matched(self):
        rows=parse_fixtures(CSV)
        p=pick(country='Austria')
        self.assertIsNone(match(p,rows,NOW))
        p=pick();p['fecha']='2026-12-10T13:00:00+00:00'
        self.assertIsNone(match(p,rows,NOW))
        p=pick(league='Bundesliga');self.assertIsNone(match(p,rows,NOW))
    def test_no_odds_after_kickoff_and_no_html(self):
        rows=parse_fixtures(CSV)
        self.assertIsNone(match(pick(),rows,datetime(2026,12,10,tzinfo=timezone.utc)))
        self.assertEqual(parse_fixtures('<html>blocked</html>'),[])
        self.assertEqual(parse_fixtures('HomeTeam,AwayTeam\nA,B'),[])
    def test_no_mix_prices_from_different_books(self):
        self.assertIsNone(prices({'B365H':'2','B365D':'3', 'AvgA':'2.5'}))
        self.assertIsNone(prices({'B365H':'garbage','B365D':'3','B365A':'2.5'}))
    def test_freeze_price_until_or_after_final(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'h.json'
            p=pick()
            first={'local':1.7,'empate':3.8,'visita':4.6,'casa':'Bet365','capturada':NOW.isoformat(),'url':'https://www.football-data.co.uk/fixtures.csv'}
            p['cuotas']=first
            empty_client=type('NoNetwork',(),{'get':lambda *a,**k:None})()
            a=reconcile(None,[p],{},empty_client,now=NOW,output=path,fetch_details=False)
            self.assertEqual(a['partidos'][0]['cuotas']['local'],1.7)
            p['cuotas']={**first,'local':1.3}
            a=reconcile(None,[p],{},empty_client,now=NOW+timedelta(hours=1),output=path,fetch_details=False)
            self.assertEqual(a['partidos'][0]['cuotas']['local'],1.7)
            a=reconcile(None,[p],{},empty_client,now=NOW+timedelta(days=2),output=path,fetch_details=False)
            self.assertEqual(a['partidos'][0]['cuotas']['local'],1.7)
    def test_fill_missing_only_before_start(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'h.json'
            p=pick()
            empty_client=type('NoNetwork',(),{'get':lambda *a,**k:None})()
            reconcile(None,[p],{},empty_client,now=NOW,output=path,fetch_details=False)
            p['cuotas']={'local':2.0,'empate':3.1,'visita':4.5,'casa':'Bet365'}
            a=reconcile(None,[p],{},empty_client,now=NOW+timedelta(hours=2),output=path,fetch_details=False)
            self.assertEqual(a['partidos'][0]['cuotas']['local'],2.0)
    def test_excel_preserves_odds_and_source(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'h.json'; out=Path(td)/'r.xlsx'
            p=pick()
            p['cuotas']={'local':1.7,'empate':3.8,'visita':4.6,'casa':'Bet365','capturada':NOW.isoformat(),'url':'https://www.football-data.co.uk/fixtures.csv'}
            client=type('NoNetwork',(),{'get':lambda *a,**k:None})()
            reconcile(None,[p],{},client,now=NOW,output=path,fetch_details=False)
            export(path,out)
            with zipfile.ZipFile(out) as z:
                xml=z.read('xl/worksheets/sheet1.xml').decode()
                self.assertIn('Cuota local (1)',xml)
                self.assertIn('Cuota empate (X)',xml)
                self.assertIn('Cuota visitante (2)',xml)
                self.assertIn('r="V2"',xml)
                self.assertIn('>1.7<',xml)
                self.assertIn('https://www.football-data.co.uk/fixtures.csv',xml)
    def test_only_upcoming_and_unique(self):
        pred=pick()
        rows=parse_fixtures(CSV)
        self.assertEqual(enrich([pred],now=NOW,loader=lambda:(rows,None))['con_cuotas'],1)
        self.assertIsNone(match(pick(), rows+[rows[0]],NOW))

if __name__=='__main__': unittest.main()
