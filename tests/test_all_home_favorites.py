"""Favoritos locales sin umbral, solo siete días móviles de calendario."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from model import analyze_fixture
import update


def fixture(i, h, a, date, status, h_goals=None, a_goals=None):
    return {'fixture': {'id': str(i), 'date': date, 'status': {'short':status}},
            'teams': {'home': {'id': str(h), 'name': f'Club {h}'},
                      'away': {'id': str(a), 'name': f'Club {a}'}},
            'goals': {'home':h_goals,'away':a_goals},
            'league': {'name':'Liga simulada', 'country':'Prueba'}}

class HomeFavoriteWithoutThreshold(unittest.TestCase):
    def setUp(self):
        self.past=fixture(1, 1, 2, '2026-09-01T10:00:00+00:00','FT',2,1)
        self.future=fixture(2, 1, 2, '2026-12-11T10:00:00+00:00','NS')

    def test_below_60_percent_still_selected_if_local_is_strictly_first(self):
        with patch('model.poisson_probs',return_value=(.41,.34,.25,[(.13,1,0)])):
            pred,reason=analyze_fixture(self.future,[self.past])
        self.assertIsNone(reason)
        self.assertEqual(pred['probabilidades']['local'],41)
        self.assertEqual(pred['confianza'],'media')
        self.assertTrue(pred['muestra_preliminar'])

    def test_no_arbitrary_40_percent_floor(self):
        with patch('model.poisson_probs',return_value=(.36,.35,.29,[(.11,1,0)])):
            pred,reason=analyze_fixture(self.future,[self.past])
        self.assertIsNotNone(pred,reason)
        self.assertEqual(pred['probabilidades']['local'],36)

    def test_away_or_draw_favorite_is_excluded(self):
        for w,d,l in ((.40,.41,.19),(.40,.19,.41),(.35,.35,.30)):
            with self.subTest(probs=(w,d,l)),patch('model.poisson_probs',return_value=(w,d,l,[(.1,1,0)])):
                pred,reason=analyze_fixture(self.future,[self.past])
                self.assertIsNone(pred)
                self.assertEqual(reason,'local_no_favorito')

    def test_zero_prior_results_is_not_invented(self):
        pred,reason=analyze_fixture(self.future,[])
        self.assertIsNone(pred)
        self.assertEqual(reason,'liga_sin_muestra')

    def test_team_without_previous_matches_uses_weak_league_priors_with_warning(self):
        new_fixture=fixture(3,3,4,'2026-12-11T10:00:00+00:00','NS')
        pred,why=analyze_fixture(new_fixture,[self.past])
        self.assertIsNotNone(pred,why)
        self.assertTrue(pred['muestra_preliminar'])
        self.assertEqual(pred['muestra']['local_total'],0)
        self.assertTrue(any('promedios suavizados' in warning for warning in pred['advertencias']))

class RollingWeekScheduleTests(unittest.TestCase):
    def test_very_short_league_far_future_not_published(self):
        old={'matchID':1,'matchDateTimeUTC':'2026-09-20T12:00:00Z','matchIsFinished':True,
             'team1':{'teamId':1,'teamName':'Club 1'},'team2':{'teamId':2,'teamName':'Club 2'},
             'matchResults':[{'resultTypeID':2,'pointsTeam1':4,'pointsTeam2':0}]}
        scheduled={'matchID':2,'matchDateTimeUTC':'2027-02-14T14:00:00Z','matchIsFinished':False,
                   'team1':{'teamId':1,'teamName':'Club 1'},'team2':{'teamId':2,'teamName':'Club 2'},
                   'matchResults':[]}
        class FakeClient:
            calls=0; stale_reads=0
            def get(self,url,headers=None):
                self.calls+=1
                return [old,scheduled] if url.endswith('/getmatchdata/bl1/2026') else []
        with tempfile.TemporaryDirectory() as tmp,patch.object(update,'OUTPUT',Path(tmp)/'predictions.json'),patch.object(update,'STALE',Path(tmp)/'cache.json'):
            with patch.dict(os.environ,{'FOOTBALL_DATA_TOKEN':'','THESPORTSDB_KEY':'','OPENAI_API_KEY':'','APP_TIMEZONE':'America/Tijuana'}):
                d=update.update(datetime(2026,12,8,20,0,tzinfo=timezone.utc),FakeClient())
            self.assertEqual(d['inicio'],'2026-12-08')
            self.assertEqual(d['fin'],'2026-12-14')
            self.assertEqual(d['cobertura']['partidos_programados'],0)
            self.assertEqual(len(d['partidos']) + len(d['datos_insuficientes']),0)
            self.assertEqual(d['cobertura']['ligas_con_datos'],1)


    def test_history_is_not_erased_when_week_moves(self):
        import json
        old={'matchID':1,'matchDateTimeUTC':'2026-09-20T12:00:00Z','matchIsFinished':True,
             'team1':{'teamId':1,'teamName':'Club 1'},'team2':{'teamId':2,'teamName':'Club 2'},
             'matchResults':[{'resultTypeID':2,'pointsTeam1':4,'pointsTeam2':0}]}
        pick={'matchID':2,'matchDateTimeUTC':'2026-12-08T23:00:00Z','matchIsFinished':False,
             'team1':{'teamId':1,'teamName':'Club 1'},'team2':{'teamId':2,'teamName':'Club 2'},'matchResults':[]}
        class FakeClient:
            calls=0;stale_reads=0
            def get(self,url,headers=None):
                self.calls+=1
                return [old,pick] if url.endswith('/getmatchdata/bl1/2026') else []
        with tempfile.TemporaryDirectory() as tmp,patch.object(update,'OUTPUT',Path(tmp)/'predictions.json'),patch.object(update,'STALE',Path(tmp)/'cache.json'):
            with patch.dict(os.environ,{'FOOTBALL_DATA_TOKEN':'','THESPORTSDB_KEY':'','OPENAI_API_KEY':'','APP_TIMEZONE':'America/Tijuana'}):
                first=update.update(datetime(2026,12,8,20,0,tzinfo=timezone.utc),FakeClient())
                history_file=Path(tmp)/'historial.json'
                self.assertEqual(len(json.loads(history_file.read_text())['partidos']),1)
                second=update.update(datetime(2026,12,9,20,0,tzinfo=timezone.utc),FakeClient())
                self.assertEqual(second['partidos'],[])
                self.assertEqual(len(json.loads(history_file.read_text())['partidos']),1)

    def test_boundary_and_next_day_rollover_in_tijuana(self):
        old={'matchID':1,'matchDateTimeUTC':'2026-09-20T12:00:00Z','matchIsFinished':True,
             'team1':{'teamId':1,'teamName':'Club 1'},'team2':{'teamId':2,'teamName':'Club 2'},
             'matchResults':[{'resultTypeID':2,'pointsTeam1':4,'pointsTeam2':0}]}
        def scheduled(i, date):
            return {'matchID':i,'matchDateTimeUTC':date,'matchIsFinished':False,
              'team1':{'teamId':1,'teamName':'Club 1'},'team2':{'teamId':2,'teamName':'Club 2'},'matchResults':[]}
        games=[old, scheduled(2,'2026-12-08T23:00:00Z'),
              scheduled(3,'2026-12-15T07:00:00Z'), # Dec 14 23:00 en Tijuana
              scheduled(4,'2026-12-15T08:00:00Z'), # Dec 15 00:00 en Tijuana
              scheduled(5,'2026-12-16T08:00:00Z')]
        class FakeClient:
            calls=0;stale_reads=0
            def get(self,url,headers=None):
                self.calls+=1
                return games if url.endswith('/getmatchdata/bl1/2026') else []
        def run(now):
            with tempfile.TemporaryDirectory() as tmp,patch.object(update,'OUTPUT',Path(tmp)/'predictions.json'),patch.object(update,'STALE',Path(tmp)/'cache.json'):
                with patch.dict(os.environ,{'FOOTBALL_DATA_TOKEN':'','THESPORTSDB_KEY':'','OPENAI_API_KEY':'','APP_TIMEZONE':'America/Tijuana'}):
                    return update.update(now,FakeClient())
        first=run(datetime(2026,12,8,20,0,tzinfo=timezone.utc))
        self.assertEqual((first['inicio'],first['fin']),('2026-12-08','2026-12-14'))
        self.assertEqual(first['cobertura']['partidos_programados'],2)
        self.assertEqual({p['id'] for p in first['partidos']+first['datos_insuficientes']},{'ol:2','ol:3'})
        second=run(datetime(2026,12,9,20,0,tzinfo=timezone.utc))
        self.assertEqual((second['inicio'],second['fin']),('2026-12-09','2026-12-15'))
        self.assertEqual(second['cobertura']['partidos_programados'],2)
        self.assertEqual({p['id'] for p in second['partidos']+second['datos_insuficientes']},{'ol:3','ol:4'})

if __name__=='__main__': unittest.main()
