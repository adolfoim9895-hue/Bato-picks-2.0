"""The Odds API: respaldo opcional de cuotas 1X2 para partidos próximos.

- Nunca altera probabilidades ni filtra pronósticos.
- No mezcla tres precios de casas distintas.
- Solo verifica coincidencias unívocas (liga, equipos, hora) ANTES del inicio.
- x-api-key en cabecera: la clave no queda en URL, cachés ni JSON publicados.
- Un mercado (h2h) y una región (eu): coste usual de un crédito por liga consultada.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from odds import division, team_key, decimal, norm

SPORTS = {
    'E0': 'soccer_epl',
    'E1': 'soccer_efl_champ',
    'SP1': 'soccer_spain_la_liga',
    'D1': 'soccer_germany_bundesliga',
    'D2': 'soccer_germany_bundesliga2',
    'I1': 'soccer_italy_serie_a',
    'F1': 'soccer_france_ligue_one',
    'N1': 'soccer_netherlands_eredivisie',
    'P1': 'soccer_portugal_primeira_liga',
}
UEFA_SPORTS = {
    'champions league': 'soccer_uefa_champs_league',
    'uefa champions league': 'soccer_uefa_champs_league',
    'europa league': 'soccer_uefa_europa_league',
    'uefa europa league': 'soccer_uefa_europa_league',
    'conference league': 'soccer_uefa_europa_conference_league',
    'uefa conference league': 'soccer_uefa_europa_conference_league',
}

URL_BASE = 'https://api.the-odds-api.com/v4/sports/'
# La API cobra por liga/mercado/región. Con 2 actualizaciones/día, 4 ligas
# por ejecución son ~240 créditos en 30 días si los cobra todos.
DEFAULT_MAX_LEAGUES = 4
DEFAULT_HORIZON_HOURS = 72
MAX_BYTES = 2_500_000
CACHE_DIR = Path(__file__).resolve().parents[1] / '.cache' / 'the_odds_api'
CACHE_TTL = timedelta(hours=6)

# Tolerancia estricta: diferencias de programación de algunos proveedores.
MAX_TIME_DIFFERENCE = timedelta(hours=2)
BOOKMAKER_ORDER = ('pinnacle','bet365','betfair','unibet','williamhill')


def utc_time(s):
    try:
        dt = datetime.fromisoformat(str(s or '').replace('Z','+00:00'))
        return dt.astimezone(timezone.utc) if dt.tzinfo is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


def sport_for(p):
    return UEFA_SPORTS.get(norm(p.get('liga'))) or SPORTS.get(division(p))


def fetch(sport, key, *, opener=None, now=None, cache_dir=None):
    """Pide UNA liga, UN mercado, UNA región; caché de 6 h sin secretos."""
    if sport not in set(SPORTS.values()) | set(UEFA_SPORTS.values()) or not key:
        return [], 'Liga no admitida o clave ausente'
    now = now or datetime.now(timezone.utc)
    path = Path(cache_dir or CACHE_DIR) / (sport + '.json')
    if path.is_file():
        try:
            entry=json.loads(path.read_text(encoding='utf-8'))
            when=utc_time(entry.get('capturada'))
            if when and timedelta(0) <= now-when <= CACHE_TTL and isinstance(entry.get('datos'),list):
                return entry['datos'],None
        except (OSError,ValueError,TypeError,AttributeError):pass
    query=urlencode({'regions':'eu','markets':'h2h',
                     'oddsFormat':'decimal','dateFormat':'iso'})
    req=Request(f'{URL_BASE}{sport}/odds?{query}',headers={
        'x-api-key':key, 'Accept':'application/json',
        'User-Agent':'BatoPicks/2.4.5 (+https://github.com)'
    })
    try:
        with (opener or urlopen)(req, timeout=12) as response:
            raw=response.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            return [],'Respuesta demasiado grande'
        decoded=json.loads(raw.decode('utf-8'))
        if not isinstance(decoded,list):
            return [],'Datos no válidos'
        try:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps({'capturada':now.isoformat(),'datos':decoded}),encoding='utf-8')
        except OSError:pass  # Cache opcional; un fallo de disco no bloquea la app.
        return decoded,None
    except Exception as exc:
        # Nunca registrar cadenas completas de excepciones ni cabeceras de request.
        # Evita exponer accidentalmente la clave si un error incluye el Request.
        return [], f'Error al consultar {sport}: {type(exc).__name__}'


def bookmaker_odds(event, now):
    """Devuelve cuotas completas 1-X-2 de una sola casa; never synthesize."""
    home=team_key(event.get('home_team'))
    away=team_key(event.get('away_team'))
    if not home or not away or home==away:
        return None
    books=event.get('bookmakers') or []
    books=sorted(books,key=lambda b:(BOOKMAKER_ORDER.index(b.get('key'))
                    if b.get('key') in BOOKMAKER_ORDER else len(BOOKMAKER_ORDER),
                    str(b.get('key'))))
    for book in books:
        updated=utc_time(book.get('last_update'))
        if updated is not None and updated > now + timedelta(minutes=5):
            continue
        for market in book.get('markets') or []:
            if market.get('key') != 'h2h':continue
            outcome_values={}
            for item in market.get('outcomes') or []:
                label=team_key(item.get('name'))
                k = 'local' if label==home else 'visita' if label==away else 'empate' if label in {'draw','tie','empate','x'} else None
                val=decimal(item.get('price'))
                if k and val is not None and k not in outcome_values:
                    outcome_values[k]=val
            if set(outcome_values)=={'local','empate','visita'}:
                return {**outcome_values,
                        'casa': str(book.get('title') or book.get('key') or 'Casa no identificada')[:80],
                        'actualizada_casa':updated.isoformat() if updated else None}
    return None


def find_match(pred, events, now):
    """No asigna la cuota de un juego parecido, reprogramado o invertido."""
    kickoff=utc_time(pred.get('fecha'))
    if kickoff is None or kickoff<=now:
        return None
    h,a=team_key(pred.get('local')),team_key(pred.get('visita'))
    if not h or not a or h==a:
        return None
    found=[]
    for e in events:
        event_time=utc_time(e.get('commence_time'))
        if event_time is None or event_time<=now or abs(event_time-kickoff)>MAX_TIME_DIFFERENCE:
            continue
        if team_key(e.get('home_team'))!=h or team_key(e.get('away_team'))!=a:
            continue
        odds=bookmaker_odds(e,now)
        if odds:
            found.append(odds)
    if len(found)!=1:
        return None
    result=found[0]
    result.update({'capturada':now.isoformat(),'fuente':'The Odds API',
                   'url':'https://the-odds-api.com/',
                   'tipo':'Cuotas consultadas antes del inicio; no necesariamente de cierre'})
    return result


def enrich(candidates, *, key='', now=None, fetcher=None, max_leagues=DEFAULT_MAX_LEAGUES,
           horizon_hours=DEFAULT_HORIZON_HOURS):
    """Rellena SOLO picks sin cuotas; agrupa por liga y limita créditos."""
    now = now or datetime.now(timezone.utc)
    result={'fuente':'The Odds API','con_cuotas':0,'ligas_consultadas':0,
            'ligas_sin_datos':0,'candidatos_sin_cuota':0,'aviso':''}
    if not key:
        result['aviso']='Proveedor opcional sin clave ODDS_API_KEY.'
        return result
    try: max_leagues=max(0,min(10,int(max_leagues)))
    except (TypeError,ValueError):max_leagues=DEFAULT_MAX_LEAGUES
    try: horizon_hours=max(1,min(168,int(horizon_hours)))
    except (TypeError,ValueError):horizon_hours=DEFAULT_HORIZON_HOURS
    groups=defaultdict(list)
    for p in candidates:
        if p.get('cuotas'):continue
        kickoff=utc_time(p.get('fecha'))
        if not kickoff or not now<kickoff<=now+timedelta(hours=horizon_hours):
            continue
        sport=sport_for(p)
        if sport:groups[sport].append((kickoff,p))
    result['candidatos_sin_cuota']=sum(len(v) for v in groups.values())
    ranked=sorted(groups, key=lambda s:(min(x[0] for x in groups[s]),-len(groups[s]),s))[:max_leagues]
    fetcher=fetcher or fetch
    for sport in ranked:
        result['ligas_consultadas']+=1
        try:
            events,error=fetcher(sport,key)
        except Exception as exc:
            events,error=[],type(exc).__name__
        if not isinstance(events,list) or error:
            result['ligas_sin_datos']+=1
            continue
        for _,p in groups[sport]:
            if p.get('cuotas'):continue
            odds=find_match(p,events,now)
            if odds:
                p['cuotas']=odds
                result['con_cuotas']+=1
    result['aviso']='Consulta limitada a ligas cercanas; sin coincidencia segura se muestra «No disponible».'
    return result
