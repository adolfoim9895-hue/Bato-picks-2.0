"""Safety tests: pre-match prediction freeze and verified results only."""
import tempfile, sys, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from history import reconcile, extract_fd, extract_ol

class FakeClient:
    def get(self,*args,**kwargs):
        raise AssertionError('No extra network expected')

class HistoryTests(unittest.TestCase):
    def test_freeze_and_result(self):
        with tempfile.TemporaryDirectory() as td:
            dest=Path(td)/'historial.json'
            now=datetime(2026,12,8,12,0,tzinfo=timezone.utc)
            p={'id':'fd:123','fecha':(now+timedelta(hours=6)).isoformat(), 'liga':'Prueba', 'local':'Local','visita':'Visitante','probabilidades':{'local':80,'empate':15,'visita':5}, 'confianza':'media','fuentes':[{'nombre':'football-data.org'}]}
            a=reconcile(None,[p],{},FakeClient(),now=now,output=dest,fetch_details=False)
            self.assertEqual(len(a['partidos']),1)
            self.assertEqual(a['partidos'][0]['probabilidades']['local'],80)
            p['probabilidades']['local']=95
            a=reconcile(None,[p],{},FakeClient(),now=now+timedelta(minutes=5),output=dest,fetch_details=False)
            self.assertEqual(a['partidos'][0]['probabilidades']['local'],80)
            self.assertEqual(a['partidos'][0]['estado'],'PENDIENTE')
            fixture={'fixture':{'id':'fd:123','status':{'short':'FT'}},'goals':{'home':2,'away':2},'event_detail':{
                'score':{'halfTime':{'home':1,'away':0},'fullTime':{'home':2,'away':2}},
                'goals':[{'minute':40,'team':{'name':'Local'}},{'minute':62,'team':{'name':'Visitante'}}], 'bookings':[{'minute':88,'card':'RED','team':{'name':'Local'}}]}}
            a=reconcile(None,[],{'fd:PL':[fixture]},FakeClient(),now=now+timedelta(hours=8),output=dest,fetch_details=False)
            r=a['partidos'][0]
            self.assertEqual(r['estado'],'FALLADO')
            self.assertEqual(r['medio_tiempo'],'1-0')
            self.assertEqual(r['resultado_final'],'2-2')
            self.assertEqual(r['goles'][0]['minuto'],"40'")
            self.assertEqual(r['rojas'][0]['minuto'],"88'")
    def test_no_retroactive_pick(self):
        with tempfile.TemporaryDirectory() as td:
            now=datetime(2026,12,8,12,0,tzinfo=timezone.utc)
            p={'id':'ol:9','fecha':(now-timedelta(hours=2)).isoformat()}
            res=reconcile(None,[p],{},FakeClient(),now=now,output=Path(td)/'h.json',fetch_details=False)
            self.assertEqual(res['partidos'],[])
    def test_unknown_red_cards_are_not_zero(self):
        data=extract_fd({'score':{'halfTime':{'home':0,'away':0},'fullTime':{'home':3,'away':2}},'bookings':[], 'goals':[]})
        self.assertIsNone(data['rojas'])
        self.assertIsNone(data['goles'])
    def test_openligadb_minutes_and_half_time(self):
        data=extract_ol({'matchResults':[{'resultTypeID':1,'pointsTeam1':1,'pointsTeam2':0}], 'goals':[{'matchMinute':29},{'matchMinute':90}]})
        self.assertEqual(data['medio_tiempo'],'1-0')
        self.assertEqual([g['minuto'] for g in data['goles']],["29'","90'"])

if __name__=='__main__':unittest.main()
