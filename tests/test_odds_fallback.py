"""Tests offline: no real The Odds API credentials or calls."""
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from odds_fallback import sport_for, find_match, enrich, bookmaker_odds, fetch, utc_time

NOW=datetime(2026,12,8,12,0,tzinfo=timezone.utc)

def pred(home='Rayo Vallecano de Madrid',away='Athletic Club', league='Primera Division',country='España',minutes=240):
    return {'id':'fd:131','fecha':(NOW+timedelta(minutes=minutes)).isoformat(),
            'liga':league,'pais':country,'local':home,'visita':away,'prob_modelo':42,
            'probabilidades':{'local':42,'empate':25,'visita':33}}

def event(home='Rayo Vallecano',away='Athletic Bilbao',minutes=240,odds=(3.05,3.04,2.56)):
    return {'home_team':home,'away_team':away,'commence_time':(NOW+timedelta(minutes=minutes)).isoformat(),
            'bookmakers':[{'key':'pinnacle','title':'Pinnacle','last_update':NOW.isoformat(),
                           'markets':[{'key':'h2h','outcomes':[{'name':away,'price':odds[2]},
                             {'name':'Draw','price':odds[1]}, {'name':home,'price':odds[0]}]}]}]}

class FallbackOddsTests(unittest.TestCase):
    def test_verified_league_mapping_and_country(self):
        self.assertEqual(sport_for(pred()),'soccer_spain_la_liga')
        self.assertEqual(sport_for(pred(league='2. Bundesliga',country='Alemania')),'soccer_germany_bundesliga2')
        self.assertEqual(sport_for(pred(league='Championship',country='England')),'soccer_efl_champ')
        self.assertIsNone(sport_for(pred(country='Mexico')))
    def test_match_requires_unique_teams_and_close_start_time(self):
        self.assertEqual(find_match(pred(),[event()],NOW)['casa'],'Pinnacle')
        self.assertEqual(find_match(pred(),[event()],NOW)['local'],3.05)
        self.assertIsNone(find_match(pred(),[event(home='Athletic Bilbao',away='Rayo Vallecano')],NOW))
        self.assertIsNone(find_match(pred(),[event(minutes=480)],NOW))
        self.assertIsNone(find_match(pred(),[event(),event()],NOW))
        self.assertIsNone(find_match(pred(minutes=-30),[event()],NOW))
    def test_never_mix_teams_bookmakers_or_incomplete_market(self):
        e=event()
        e['bookmakers'][0]['markets'][0]['outcomes']=[{'name':'Rayo Vallecano','price':3.1},
           {'name':'Athletic Bilbao','price':2.55}]
        e['bookmakers'].append({'key':'unibet','title':'Unibet','markets':[{'key':'h2h',
                                'outcomes':[{'name':'Draw','price':3.4}]}]})
        self.assertIsNone(bookmaker_odds(e,NOW))
        self.assertIsNone(find_match(pred(),[e],NOW))
    def test_reject_wrong_country_and_mismatched_teams(self):
        self.assertIsNone(find_match(pred(home='FC Barcelona'),[event()],NOW))
        self.assertIsNone(sport_for(pred(league='Primera Division',country='Argentina')))
    def test_multiple_leagues_selected_only_if_price_missing_within_horizon(self):
        p=pred()
        q=pred(home='Hamburger SV',away='FC Schalke 04',league='Bundesliga',country='Alemania',minutes=360)
        saved=pred(home='Hertha BSC',away='Darmstadt',league='2. Bundesliga',country='Alemania')
        saved['cuotas']={'local':1.4,'empate':5.0,'visita':8.0}
        far=pred(home='Manchester United',away='Arsenal',league='Premier League',country='Inglaterra',minutes=10000)
        call_log=[]
        def fake(sport,key):
            call_log.append((sport,key))
            if sport=='soccer_spain_la_liga':return [event()],None
            return [],None
        count=enrich([p,q,saved,far],key='SECRET',now=NOW,fetcher=fake,max_leagues=1)
        self.assertEqual(count['ligas_consultadas'],1)
        self.assertEqual(count['con_cuotas'],1)
        self.assertEqual(p['cuotas']['local'],3.05)
        self.assertEqual(saved['cuotas']['local'],1.4)
        self.assertFalse('cuotas' in far)
        self.assertEqual(call_log[0],('soccer_spain_la_liga','SECRET'))
        self.assertEqual(count['candidatos_sin_cuota'],2)
    def test_german_team_aliases_do_not_drop_supported_matches(self):
        p=pred(home='1. FC Magdeburg',away='1. FC Nürnberg',league='2. Bundesliga',country='Alemania')
        e=event(home='Magdeburg',away='Nurnberg')
        self.assertEqual(find_match(p,[e],NOW)['local'],3.05)
        p2=pred(home='Hamburger SV',away='FC Schalke 04',league='Bundesliga',country='Alemania')
        e2=event(home='Hamburg',away='Schalke')
        self.assertEqual(find_match(p2,[e2],NOW)['empate'],3.04)
        p3=pred(home='DSC Arminia Bielefeld',away='1. FC Kaiserslautern',league='2. Bundesliga',country='Alemania')
        e3=event(home='Arminia Bielefeld',away='Kaiserslautern')
        self.assertEqual(find_match(p3,[e3],NOW)['visita'],2.56)

    def test_72_hour_window_includes_matches_about_60_hours_away(self):
        p=pred(minutes=60*60)
        e=event(minutes=60*60)
        calls=[]
        def fake(sport,key):
            calls.append(sport)
            return [e],None
        stats=enrich([p],key='SECRET',now=NOW,fetcher=fake,horizon_hours=72)
        self.assertEqual(stats['con_cuotas'],1)
        self.assertEqual(calls,['soccer_spain_la_liga'])
        p2=pred(minutes=74*60)
        stats2=enrich([p2],key='SECRET',now=NOW,fetcher=fake,horizon_hours=72)
        self.assertEqual(stats2['con_cuotas'],0)

    def test_absent_api_key_skips_everything(self):
        p=pred()
        self.assertEqual(enrich([p],now=NOW)['ligas_consultadas'],0)
        self.assertNotIn('cuotas',p)
    def test_never_send_key_in_url(self):
        cap=[]
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,n):return json.dumps([event()]).encode()
        def fake_opener(req,timeout=0):
            cap.append(req)
            return Response()
        # Usar un directorio aislado. La caché compartida de GitHub Actions
        # puede contener datos de ejecuciones anteriores y omitir el opener.
        with tempfile.TemporaryDirectory() as isolated_cache:
            rows,error=fetch('soccer_spain_la_liga','PRIVATE_987',
                             opener=fake_opener,cache_dir=isolated_cache)
        self.assertIsNone(error)
        self.assertEqual(len(rows),1)
        self.assertEqual(len(cap),1)
        self.assertNotIn('PRIVATE_987',cap[0].full_url)
        self.assertEqual(cap[0].get_header('X-api-key'),'PRIVATE_987')
        self.assertIn('markets=h2h',cap[0].full_url)
        self.assertIn('regions=eu',cap[0].full_url)
    def test_cache_avoids_extra_spending_during_repeated_uploads(self):
        calls=[]
        class Response:
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def read(self,n):return json.dumps([event()]).encode()
        def fake(req,timeout=0):
            calls.append(req.full_url)
            return Response()
        with tempfile.TemporaryDirectory() as d:
            a,err=fetch('soccer_spain_la_liga','PRIVATE',opener=fake,now=NOW,cache_dir=d)
            b,err=fetch('soccer_spain_la_liga','PRIVATE',opener=fake,
                        now=NOW+timedelta(hours=5),cache_dir=d)
            self.assertEqual(a,b)
            self.assertEqual(len(calls),1)
            serialized=(Path(d)/'soccer_spain_la_liga.json').read_text()
            self.assertNotIn('PRIVATE',serialized)
            fetch('soccer_spain_la_liga','PRIVATE',opener=fake,
                  now=NOW+timedelta(hours=7),cache_dir=d)
            self.assertEqual(len(calls),2)

    def test_quoted_price_not_model_input(self):
        p=pred()
        original=dict(p['probabilidades'])
        enrich([p],key='SECRET',now=NOW,fetcher=lambda sport,key:([event()],None))
        self.assertEqual(p['probabilidades'],original)

if __name__=='__main__':unittest.main()
