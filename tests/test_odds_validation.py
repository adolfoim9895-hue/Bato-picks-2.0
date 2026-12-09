"""Evita romper la publicación cuando llega una cuota del respaldo."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from validate_data import verify

class OddsValidationTests(unittest.TestCase):
    def _sample(self,source):
        now=datetime(2026,12,8,12,tzinfo=timezone.utc)
        return {'version':2,'estado':'ok','inicio':'2026-12-08','fin':'2026-12-14',
                'datos_insuficientes':[],
                'partidos':[{'local':'Rayo Vallecano','visita':'Athletic Club',
                    'fecha':(now+timedelta(hours=60)).isoformat(),'confianza':'media',
                    'probabilidades':{'local':42,'empate':25,'visita':33},'prob_modelo':0.42,
                    'goles_esperados':{'local':1.48,'visita':1.3},'goles_probabilidades':{},
                    'fuentes':[],
                    'cuotas':{'local':3.05,'empate':3.04,'visita':2.56,'casa':'Pinnacle',
                        'fuente':source,'url':'https://the-odds-api.com/',
                        'capturada':now.isoformat()}}]}
    def test_the_odds_api_can_be_published(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'predictions.json'
            f.write_text(json.dumps(self._sample('The Odds API')),encoding='utf-8')
            self.assertTrue(verify(f))
    def test_unknown_odd_source_still_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'predictions.json'
            f.write_text(json.dumps(self._sample('Fuente sin verificar')),encoding='utf-8')
            with self.assertRaises(AssertionError):verify(f)

if __name__=='__main__':unittest.main()
