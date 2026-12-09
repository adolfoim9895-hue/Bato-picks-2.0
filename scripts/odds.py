"""Read pre-match 1X2 prices from Football-Data.co.uk's published fixtures CSV.

Prices are informational, NEVER model inputs. Strict league/date/team matching and
unavailable-by-default avoid silently attributing another match's prices.
"""
from __future__ import annotations
import csv
import io
import re
import unicodedata
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

URL = 'https://www.football-data.co.uk/fixtures.csv'
# Official fixtures download link on football-data.co.uk/matches.php
BACKUP_URL = 'https://football-data.co.uk/matches/resources/fixtures.csv'
MAX_BYTES = 3_000_000

# Division codes defined by Football-Data.co.uk; never mix leagues simply
# because two clubs have similar names.
DIVS = {
    'premier league': 'E0', 'championship': 'E1',
    'la liga': 'SP1', 'laliga': 'SP1', 'primera division': 'SP1',
    'bundesliga': 'D1', '2 bundesliga': 'D2', 'segunda bundesliga': 'D2',
    'serie a': 'I1', 'ligue 1': 'F1', 'eredivisie': 'N1',
    'primeira liga': 'P1', 'liga portugal': 'P1',
}
COUNTRIES = {
    'E0': ('england','inglaterra'), 'E1': ('england','inglaterra'),
    'SP1': ('spain','espana','españa'),
    'D1': ('germany','alemania'), 'D2': ('germany','alemania'),
    'I1': ('italy','italia'), 'F1': ('france','francia'),
    'N1': ('netherlands','holanda','paises bajos'),
    'P1': ('portugal',),
}
ALIASES = {
    'wolverhampton wanderers':'wolves', 'wolverhampton':'wolves',
    'leeds united':'leeds', 'nott m forest':'nottm forest',
    'nottingham forest':'nottm forest', 'brighton hove albion':'brighton',
    'manchester united':'man united', 'manchester city':'man city',
    'tottenham hotspur':'tottenham', 'west ham united':'west ham',
    'newcastle united':'newcastle', 'brighton and hove albion':'brighton',
    'nottingham forest':'nottm forest',
    'fc barcelona':'barcelona', 'atletico de madrid':'ath madrid', 'atletico madrid':'ath madrid',
    'athletic club bilbao':'ath bilbao', 'athletic bilbao':'ath bilbao',
    'real sociedad san sebastian':'sociedad', 'real sociedad':'sociedad',
    'deportivo alaves':'alaves', 'rayo vallecano':'vallecano',
    'ca osasuna':'osasuna', 'rcd espanyol de barcelona':'espanyol',
    'rc celta de vigo':'celta', 'rc celta de vigo':'celta',
    'real betis balompie':'betis', 'real betis':'betis',
    'athletic club':'ath bilbao', 'rayo vallecano de madrid':'vallecano',
    'sporting clube de portugal':'sp lisbon', 'sporting cp':'sp lisbon',
    'fc porto':'porto', 'sl benfica':'benfica',
    'sc braga':'braga', 'vitoria sc':'guimaraes', 'vitoria guimaraes':'guimaraes',
    '1 fc nurnberg':'nurnberg', 'fc nurnberg':'nurnberg',
    'nuremberg':'nurnberg', 'schalke':'schalke 04',
    'dsc arminia bielefeld':'bielefeld', 'arminia bielefeld':'bielefeld',
    'sv darmstadt 98':'darmstadt', 'hertha bsc':'hertha',
    'bayer 04 leverkusen':'leverkusen', 'vfb stuttgart':'stuttgart',
    'sv werder bremen':'werder bremen',
    '1 fc koln':'cologne', '1 fc kaiserslautern':'kaiserslautern',
    'borussia monchengladbach':'m gladbach', 'borussia dortmund':'dortmund',
    'fc bayern munchen':'bayern munich', 'bayern munchen':'bayern munich',
    'vfl wolfsburg':'wolfsburg', 'eintracht frankfurt':'ein frankfurt',
    'sc freiburg':'freiburg', 'tsg 1899 hoffenheim':'hoffenheim',
    'tsg hoffenheim':'hoffenheim', '1 fc union berlin':'union berlin',
    '1 fc heidenheim 1846':'heidenheim', 'fc schalke 04':'schalke 04',
    'hamburger sv':'hamburg', 'sv elversberg':'elversberg',
    'karlsruher sc':'karlsruhe', 'sc paderborn 07':'paderborn',
    'spvgg greuther furth':'greuther furth', '1 fc magdeburg':'magdeburg',
    'fc twente 65':'twente', 'willem ii tilburg':'willem ii',
    'ajax amsterdam':'ajax', 'feyenoord rotterdam':'feyenoord',
    'psv eindhoven':'psv', 'nec nijmegen':'nijmegen',
    'sc heerenveen':'heerenveen', 'rkc waalwijk':'waalwijk',
    'paris saint germain':'paris sg', 'paris fc':'paris fc',
    'olympique de marseille':'marseille', 'olympique lyonnais':'lyon',
    'as monaco':'monaco', 'angers sco':'angers',
    'lille osc':'lille', 'racing club de lens':'lens',
    'ssc napoli':'napoli', 'ac milan':'milan', 'inter milan':'inter',
    'fc internazionale milano':'inter', 'fc inter milan':'inter',
    'acf fiorentina':'fiorentina', 'as roma':'roma',
    'atalanta bc':'atalanta', 'us lecce':'lecce', 'us sassuolo calcio':'sassuolo',
    'parma calcio 1913':'parma', 'bologna fc 1909':'bologna',
    'como 1907':'como', 'genoa cfc':'genoa', 'cagliari calcio':'cagliari',
}


def norm(s):
    s = unicodedata.normalize('NFKD',str(s or '')).encode('ascii','ignore').decode().lower()
    s = re.sub(r'[^a-z0-9 ]',' ',s)
    return re.sub(r'\s+',' ',s).strip()


def team_key(name):
    s = norm(name)
    if s in ALIASES: return ALIASES[s]
    # Strip generic FC markers, but preserve Paris FC to avoid PSG mix-ups.
    s = re.sub(r'^(fc|cf|afc|sc) ', '', s)
    s = re.sub(r' (fc|cf|afc|sc)$', '', s) if s != 'paris fc' else s
    return ALIASES.get(s,s)


def division(pred):
    name = norm(pred.get('liga'))
    code = DIVS.get(name)
    if not code:
        return None
    country = norm(pred.get('pais'))
    if country and country not in {norm(x) for x in COUNTRIES[code]}:
        return None
    return code


def csv_date(value):
    value = (value or '').strip()
    for fmt in ('%d/%m/%Y','%d/%m/%y','%d-%m-%Y','%d-%m-%y','%Y-%m-%d'):
        try: return datetime.strptime(value,fmt).date()
        except ValueError: pass
    return None


def decimal(value):
    try:
        n = float(str(value).strip())
        return round(n,3) if 1.001 <= n <= 1000 else None
    except (ValueError, TypeError): return None


def prices(row):
    # A complete, simultaneous set from a SINGLE bookmaker is preferred.
    # No mixing local odds from one bookmaker with draw/away from another.
    for prefix,label in [('B365','Bet365'),('Avg','Media de casas'),('PS','Pinnacle'),('WH','William Hill'),('BW','Bwin')]:
        odds = [decimal(row.get(prefix+s)) for s in ('H','D','A')]
        if all(x is not None for x in odds):
            return {'local':odds[0],'empate':odds[1],'visita':odds[2],'casa':label}
    return None


def parse_fixtures(text):
    # Invalid response, HTML captive portal, or empty file -> no prices.
    if not text or len(text) > MAX_BYTES or '<html' in text[:500].lower():
        return []
    reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
    if not set(('Div','Date','HomeTeam','AwayTeam')).issubset(reader.fieldnames or []):
        return []
    rows=[]
    for r in reader:
        d=csv_date(r.get('Date'))
        if not d or not norm(r.get('HomeTeam')) or not norm(r.get('AwayTeam')):
            continue
        odd=prices(r)
        if odd:
            rows.append({'div':str(r.get('Div','')).strip().upper(), 'date':d,
                         'home':team_key(r['HomeTeam']),'away':team_key(r['AwayTeam']),
                         'odds':odd})
    return rows


def match(pred, rows, now=None):
    now=now or datetime.now(timezone.utc)
    kickoff=datetime.fromisoformat(str(pred['fecha']).replace('Z','+00:00'))
    if kickoff.tzinfo is None: return None
    if kickoff <= now: return None  # never acquire prices after kickoff
    league=division(pred)
    if league is None: return None
    # Dates in Football-Data.co.uk are UK-local football dates.
    uk_date=kickoff.astimezone(ZoneInfo('Europe/London')).date()
    home,away=team_key(pred.get('local')),team_key(pred.get('visita'))
    matches=[r for r in rows if r['div']==league and r['date']==uk_date and
             r['home']==home and r['away']==away]
    if len(matches)!=1: return None  # mismatches or ambiguity never guessed
    return {**matches[0]['odds'], 'capturada':now.isoformat(),
            'fuente':'Football-Data.co.uk', 'url':URL,
            'tipo':'Cuotas prepartido publicadas; no necesariamente de cierre'}


def fetch_csv(opener=None):
    opener=opener or urlopen
    errors=[]
    for url in (URL,BACKUP_URL):
        try:
            req=Request(url,headers={'User-Agent':'RadarLocalBatoPicks/2.3 (+https://github.com)',
                                     'Accept':'text/csv,text/plain;q=0.9'})
            with opener(req,timeout=15) as r:
                data=r.read(MAX_BYTES+1)
            if len(data)>MAX_BYTES: raise ValueError('CSV demasiado grande')
            # cp1252 fallback for legacy exports
            try: decoded=data.decode('utf-8-sig')
            except UnicodeDecodeError: decoded=data.decode('cp1252',errors='replace')
            rows=parse_fixtures(decoded)
            if rows: return rows,None
            errors.append('CSV sin partidos/cuotas 1X2 reconocibles')
        except Exception as exc:
            errors.append(type(exc).__name__)
    return [], 'Cuotas no disponibles: '+', '.join(errors[:2])


def enrich(candidates, now=None, loader=None):
    now=now or datetime.now(timezone.utc)
    if not candidates:
        return {'con_cuotas':0,'total_consultables':0,'fuente':'Football-Data.co.uk',
                'aviso':'Sin pronósticos pendientes; no se consultan cuotas.'}
    loader=loader or fetch_csv
    try: rows,error=loader()
    except Exception as exc: rows,error=[],type(exc).__name__
    count=0
    for p in candidates:
        if p.get('cuotas'): continue
        val=match(p,rows,now)
        if val:
            p['cuotas']=val
            count+=1
    return {'con_cuotas':count,'total_consultables':len(candidates),'fuente':'Football-Data.co.uk',
            'aviso':error if error else 'El feed solo cubre algunas ligas y fechas; ausencia de cuota no es cuota cero.'}
