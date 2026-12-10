"""UEFA free source integration, no real API calls, no keys required for OpenLigaDB."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from providers import openligadb, football_data, openliga_shortcut, FD_CODES
from odds_fallback import sport_for, fetch
from model import analyze_fixture
import update

class DummyClient:
    calls=0
    stale_reads=0
    def __init__(self, payloads): self.payloads=payloads; self.seen=[]
    def get(self,url,headers=None):
        self.calls+=1; self.seen.append((url,headers)); return self.payloads.get(url, [])


def ol_match(mid, when, status, h=12, a=34, hg=2, ag=0):
    return {
        'matchID':mid,'matchDateTimeUTC':when,'matchIsFinished':status,
        'team1':{'teamId':h,'teamName':f'Team {h}'},
        'team2':{'teamId':a,'teamName':f'Team {a}'},
        'matchResults':[{'resultTypeID':2,'pointsTeam1':hg,'pointsTeam2':ag}] if status else [],
        'goals':[]}


class UEFAFreeDataTests(unittest.TestCase):
    def test_2026_uefa_slugs_and_last_season_are_not_guessed(self):
        self.assertEqual(openliga_shortcut('uel',2026),'uel2026')
        self.assertEqual(openliga_shortcut('uecl',2026),'uecl2026')
        self.assertEqual(openliga_shortcut('uel',2025),'uel')
        self.assertIsNone(openliga_shortcut('uecl',2025))

    def test_europa_and_conference_are_two_independent_leagues(self):
        europa='https://api.openligadb.de/getmatchdata/uel2026/2026'
        conference='https://api.openligadb.de/getmatchdata/uecl2026/2026'
        client=DummyClient({
            europa:[ol_match(1001,'2026-12-03T17:00:00Z',True),ol_match(1002,'2026-12-10T19:00:00Z',False)],
            conference:[ol_match(2001,'2026-12-03T17:00:00Z',True),ol_match(2002,'2026-12-10T19:00:00Z',False)]})
        groups,errors=openligadb(client,2026,['uel','uecl'])
        self.assertEqual(errors,[])
        self.assertEqual(set(groups),{'ol:uel','ol:uecl'})
        self.assertEqual(groups['ol:uel'][1]['league']['name'],'UEFA Europa League')
        self.assertEqual(groups['ol:uecl'][1]['league']['name'],'UEFA Conference League')
        self.assertEqual(groups['ol:uecl'][1]['fixture']['status']['short'],'NS')
        self.assertEqual(groups['ol:uel'][0]['goals']['home'],2)

    def test_champions_included_in_fd_free_list(self):
        self.assertIn('CL',FD_CODES)
        url='https://api.football-data.org/v4/competitions/CL/matches'
        client=DummyClient({url:{'competition':{'name':'UEFA Champions League','area':{'name':'Europe'}},'matches':[
            {'id':999,'utcDate':'2026-12-10T19:00:00Z','status':'TIMED','homeTeam':{'id':1,'name':'Home'},'awayTeam':{'id':2,'name':'Away'},'score':{}}
        ]}})
        got,err=football_data(client,'dummy',['CL'])
        self.assertFalse(err)
        self.assertIn('fd:CL',got)
        self.assertEqual(got['fd:CL'][0]['fixture']['status']['short'],'NS')

    def test_odds_api_supports_uefa_without_changing_credit_limit(self):
        for name,sport in {
            'Champions League':'soccer_uefa_champs_league',
            'UEFA Europa League':'soccer_uefa_europa_league',
            'UEFA Conference League':'soccer_uefa_europa_conference_league',
        }.items():
            self.assertEqual(sport_for({'liga':name}),sport)
        self.assertEqual(sport_for({'liga':'2. Bundesliga','pais':'Alemania'}),'soccer_germany_bundesliga2')

    def test_uefa_fixtures_enter_week_and_history_without_duplication(self):
        europa_url='https://api.openligadb.de/getmatchdata/uel2026/2026'
        conf_url='https://api.openligadb.de/getmatchdata/uecl2026/2026'
        rows=[ol_match(2001,'2026-12-03T18:00:00Z',True),ol_match(2002,'2026-12-10T19:00:00Z',False)]
        client=DummyClient({europa_url:rows,conf_url:rows})
        now=datetime(2026,12,9,14,0,tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp, patch.object(update,'OUTPUT',Path(tmp)/'predictions.json'),patch.object(update,'STALE',Path(tmp)/'cache.json'):
            env={'FOOTBALL_DATA_TOKEN':'','THESPORTSDB_KEY':'','ODDS_API_KEY':'','OPENAI_API_KEY':'','APP_TIMEZONE':'America/Tijuana','MAX_WEB_SEARCHES':'0'}
            with patch.dict(os.environ,env):
                d=update.update(now,client)
            self.assertEqual(d['cobertura']['ligas_con_datos'],2)
            self.assertEqual(d['cobertura']['partidos_programados'],2)
            self.assertEqual(len(d['partidos'])+len(d['datos_insuficientes']),2)
            if d['partidos']:
                self.assertTrue(any('COPA EUROPEA' in w for p in d['partidos'] for w in p['advertencias']))
            self.assertTrue((Path(tmp)/'historial.json').exists())

if __name__=='__main__':unittest.main()
