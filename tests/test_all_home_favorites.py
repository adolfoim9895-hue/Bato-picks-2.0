"""Cobertura sin límite de 60%, muestras mínimas ni ventana de siete días."""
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

class FullScheduleTests(unittest.TestCase):
    def test_very_short_league_and_far_future_still_processed(self):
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
            self.assertEqual(d['fin'],'2027-02-14')
            self.assertEqual(d['cobertura']['partidos_programados'],1)
            self.assertEqual(len(d['partidos']) + len(d['datos_insuficientes']),1)
            self.assertEqual(d['cobertura']['ligas_con_datos'],1)
            self.assertEqual(len(d['partidos']),1)

if __name__=='__main__': unittest.main()
