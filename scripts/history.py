"""Persist the first pre-match pick and reconcile it only with verified final scores.

No prediction is recomputed retrospectively. Missing data remains pending/unknown.
"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / 'data' / 'historial.json'


def empty():
    return {'version': 1, 'partidos': []}


def load(path=None):
    path = Path(path or HISTORY)
    if not path.exists():
        return empty()
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or not isinstance(data.get('partidos'), list):
        raise ValueError('Historial inválido: no se sobrescribirá')
    return data


def minute(value, extra=None):
    if value is None or value == '':
        return None
    try:
        value = int(value)
        extra = int(extra or 0)
    except (ValueError, TypeError):
        return None
    if value < 0 or value > 150 or extra < 0 or extra > 30:
        return None
    return f"{value}+{extra}'" if extra else f"{value}'"


def extract_fd(payload):
    """Only use events explicitly provided by the service/tier."""
    score = payload.get('score') or {}
    half = score.get('halfTime') or {}
    mt = f"{half['home']}-{half['away']}" if type(half.get('home')) is int and type(half.get('away')) is int else None
    goal_events = payload.get('goals')
    goals = None
    if isinstance(goal_events, list):
        observed = []
        for event in goal_events:
            m = minute(event.get('minute'), event.get('injuryTime'))
            if m:
                observed.append({'minuto': m, 'equipo': (event.get('team') or {}).get('name'), 'tipo': event.get('type')})
        # Free feeds can expose an empty list with no permission for full events:
        # do not treat it as proof there were zero goals in a scored match.
        full = score.get('fullTime') or {}
        total = (full.get('home') or 0) + (full.get('away') or 0)
        if observed or total == 0:
            goals = observed
    booking_events = payload.get('bookings')
    reds = None
    if isinstance(booking_events, list):
        observed = []
        for event in booking_events:
            if str(event.get('card', '')).upper() in ('RED','YELLOW_RED','SECOND_YELLOW'):
                m = minute(event.get('minute'), event.get('injuryTime'))
                if m:
                    observed.append({'minuto': m, 'equipo': (event.get('team') or {}).get('name'), 'tipo': event.get('card')})
        # Empty does not reliably mean verified zero when the API tier excludes bookings.
        if observed:
            reds = observed
    return {'medio_tiempo': mt, 'goles': goals, 'rojas': reds}


def extract_ol(payload):
    half = next((r for r in (payload.get('matchResults') or []) if
        r.get('resultTypeID', r.get('resultTypeId')) == 1 or str(r.get('resultName','')).lower() in ('halbzeit','halbzeitergebnis')), {})
    mt = f"{half['pointsTeam1']}-{half['pointsTeam2']}" if type(half.get('pointsTeam1')) is int and type(half.get('pointsTeam2')) is int else None
    goal_events = payload.get('goals')
    goals = None
    if isinstance(goal_events, list):
        observed = []
        for event in goal_events:
            m = minute(event.get('matchMinute'))
            if m:
                # OpenLigaDB goal objects usually have cumulative scores, not a team field.
                observed.append({'minuto': m, 'equipo': None, 'tipo': 'penal' if event.get('isPenalty') else 'autogol' if event.get('isOwnGoal') else None})
        if observed or len(goal_events) == 0 and ((payload.get('matchResults') or []) and
                (next((r for r in payload.get('matchResults') or [] if r.get('resultTypeID') == 2), {}).get('pointsTeam1') == 0) and
                (next((r for r in payload.get('matchResults') or [] if r.get('resultTypeID') == 2), {}).get('pointsTeam2') == 0)):
            goals = observed
    return {'medio_tiempo': mt, 'goles': goals, 'rojas': None}


def snapshot(p, now):
    return {
        'id': str(p['id']), 'fecha': p['fecha'], 'liga': p['liga'], 'pais': p.get('pais',''),
        'local': p['local'], 'visita': p['visita'], 'probabilidades': p['probabilidades'],
        'prob_modelo': p.get('prob_modelo'), 'confianza': p.get('confianza','media'),
        'marcador_estimado': p.get('marcador'), 'primera_publicacion': now.isoformat(),
        'cuotas': p.get('cuotas'), 'estado': 'PENDIENTE', 'acierto': None, 'medio_tiempo': None,
        'resultado_final': None, 'goles': None, 'rojas': None,
        'fuente': (p.get('fuentes') or [{}])[0].get('nombre',''), 'actualizacion_resultado': None
    }


def reconcile(_unused, candidates, sources, client, token='', now=None, output=None, fetch_details=True):
    now = now or datetime.now(timezone.utc)
    archive = load(output)
    by_id = {r['id']: r for r in archive['partidos']}
    changed = False
    for p in candidates:
        pid = str(p['id'])
        if pid not in by_id:
            try: kickoff = datetime.fromisoformat(p['fecha'].replace('Z','+00:00'))
            except (TypeError, ValueError): continue
            if kickoff <= now: continue  # never create a retrospective pick
            by_id[pid] = snapshot(p, now)
            changed = True
    # Fill a missing price only from another observation made BEFORE kickoff;
    # once saved, prices and their observation time are immutable.
    for p in candidates:
        r = by_id.get(str(p['id']))
        if r is None or r.get('cuotas') or not p.get('cuotas'):
            continue
        try: kickoff = datetime.fromisoformat(r['fecha'].replace('Z','+00:00'))
        except (TypeError, ValueError): continue
        if now < kickoff:
            r['cuotas'] = p['cuotas']
            changed = True
    matches = {}
    for items in sources.values():
        for m in items:
            matches[str(m['fixture']['id'])] = m
    detail_budget = 2  # limit additional match lookups in the free plan
    for row in sorted(by_id.values(), key=lambda r:r['fecha'], reverse=True):
        if row['estado'] in {'ACERTADO','FALLADO'} and row['medio_tiempo'] is not None and row['goles'] is not None and row['rojas'] is not None:
            continue
        try: kickoff = datetime.fromisoformat(row['fecha'].replace('Z','+00:00'))
        except (TypeError,ValueError): continue
        if kickoff > now: continue
        fixture = matches.get(row['id'])
        payload = None
        current_source = row['id'].split(':',1)[0]
        # Only call per-match detail for old picks, never for all scheduled fixtures.
        tries = int(row.get('detalle_consultas',0))
        should_refresh = row['estado']=='PENDIENTE' or row['medio_tiempo'] is None or row['goles'] is None or row['rojas'] is None
        if fetch_details and detail_budget and should_refresh and tries < 3 and (fixture is None or fixture['fixture']['status']['short'] == 'FT'):
            try:
                if current_source == 'fd' and token:
                    payload = client.get('https://api.football-data.org/v4/matches/'+row['id'].split(':',1)[1], {'X-Auth-Token': token})
                elif current_source == 'ol':
                    payload = client.get('https://api.openligadb.de/getmatchdata/'+row['id'].split(':',1)[1])
                if payload is not None:
                    detail_budget -= 1
                    row['detalle_consultas'] = tries+1
                    changed = True
            except Exception:
                detail_budget -= 1  # do not overwhelm an unavailable provider
                pass  # never fabricate or erase a prior result
        is_final = fixture is not None and fixture['fixture']['status']['short'] == 'FT'
        score_h = score_a = None
        if is_final:
            score_h = (fixture.get('goals') or {}).get('home')
            score_a = (fixture.get('goals') or {}).get('away')
        if payload is not None:
            if current_source == 'fd' and payload.get('status') == 'FINISHED':
                sc = (payload.get('score') or {}).get('fullTime') or {}
                if type(sc.get('home')) is int and type(sc.get('away')) is int:
                    is_final, score_h, score_a = True, sc['home'], sc['away']
            if current_source == 'ol' and payload.get('matchIsFinished'):
                final = next((r for r in payload.get('matchResults') or [] if r.get('resultTypeID',r.get('resultTypeId')) == 2),{})
                if type(final.get('pointsTeam1')) is int and type(final.get('pointsTeam2')) is int:
                    is_final,score_h,score_a = True,final['pointsTeam1'],final['pointsTeam2']
        if is_final and type(score_h) is int and type(score_a) is int:
            new_state = 'ACERTADO' if score_h > score_a else 'FALLADO'
            if row['estado'] != new_state or row['resultado_final'] != f'{score_h}-{score_a}':
                row.update(estado=new_state, acierto=(score_h>score_a), resultado_final=f'{score_h}-{score_a}', actualizacion_resultado=now.isoformat())
                changed = True
        event_payload = payload if payload is not None else (fixture or {}).get('event_detail')
        if event_payload is not None and is_final:
            events = extract_fd(event_payload) if current_source=='fd' else extract_ol(event_payload) if current_source=='ol' else {}
            for k in ('medio_tiempo','goles','rojas'):
                if events.get(k) is not None and row.get(k) != events[k]:
                    row[k] = events[k]
                    changed = True
        # Free-tier absence means unknown, not confirmed zero reds or goals.
    if changed:
        archive['partidos'] = sorted(by_id.values(), key=lambda r:(r['fecha'],r['id']))
        archive['actualizado'] = now.isoformat()
        path = Path(output or HISTORY)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(archive,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return archive
