"""Generate the Excel report from persistent, pre-match frozen picks."""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from history import HISTORY

ROOT = Path(__file__).resolve().parents[1]
XLSX = ROOT / 'data' / 'historial.xlsx'


def events(items):
    if items is None: return 'No disponible'
    if not items: return 'Sin eventos confirmados'
    return ', '.join(x['minuto'] + (f" ({x['equipo']})" if x.get('equipo') else '') for x in items)


def export(source=None, dest=None):
    import xlsxwriter
    p = Path(source or HISTORY)
    history = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'partidos':[]}
    target = Path(dest or XLSX)
    target.parent.mkdir(parents=True,exist_ok=True)
    wb = xlsxwriter.Workbook(str(target), {'constant_memory': True})
    sheet = wb.add_worksheet('Pronósticos')
    headers = ['Liga','Fecha (Tijuana)','Hora (Tijuana)','Local','Visitante',
               'Pronóstico','Prob. local (%)','Prob. empate (%)','Prob. visita (%)',
               'Confianza estadística','Marcador esperado','Medio tiempo','Marcador final',
               'Minutos de goles','Minutos tarjetas rojas','¿Ganó el local?','Evaluación',
               'Fecha de primera publicación','Última actualización','Proveedor','ID del partido',
               'Cuota local (1)','Cuota empate (X)','Cuota visitante (2)',
               'Casa / referencia de cuota','Fecha consulta cuota (UTC)','Fuente de cuota']
    title = wb.add_format({'bold': True,'font_color':'white','bg_color':'#123047','align':'center','valign':'vcenter','text_wrap':True})
    regular = wb.add_format({'valign':'top'})
    wrapped = wb.add_format({'valign':'top','text_wrap':True})
    yes = wb.add_format({'bg_color':'#DDF5E8','font_color':'#11633E'})
    no = wb.add_format({'bg_color':'#FCE6E6','font_color':'#9C2525'})
    sheet.set_row(0,32)
    for col,h in enumerate(headers): sheet.write(0,col,h,title)
    for i,row in enumerate(history.get('partidos',[]),1):
        dt = datetime.fromisoformat(row['fecha'].replace('Z','+00:00')).astimezone(ZoneInfo('America/Tijuana'))
        h = row.get('probabilidades') or {}
        odd=row.get('cuotas') or {}
        record = [row.get('liga'),dt.strftime('%Y-%m-%d'),dt.strftime('%H:%M'),row.get('local'),row.get('visita'),
                  'Victoria local',h.get('local'),h.get('empate'),h.get('visita'),row.get('confianza'),row.get('marcador_estimado'),
                  row.get('medio_tiempo') or 'No disponible',row.get('resultado_final') or 'Pendiente',
                  events(row.get('goles')),events(row.get('rojas')),
                  'Sí' if row.get('acierto') is True else 'No' if row.get('acierto') is False else 'Pendiente',
                  row.get('estado','PENDIENTE'),row.get('primera_publicacion',''),row.get('actualizacion_resultado') or '',
                  row.get('fuente',''),row.get('id'),
                  odd.get('local'),odd.get('empate'),odd.get('visita'),
                  odd.get('casa') or 'No disponible',odd.get('capturada') or 'No disponible',
                  odd.get('url') or 'No disponible']
        for c,val in enumerate(record):
            fmt = yes if c==16 and val=='ACERTADO' else no if c==16 and val=='FALLADO' else wrapped if c in (3,4,13,14) else regular
            if val is None:val='No disponible'
            if isinstance(val,str):sheet.write_string(i,c,val,fmt)  # do not interpret formulas from team names
            else:sheet.write_number(i,c,val,fmt)
    sheet.freeze_panes(1,0)
    sheet.autofilter(0,0,max(1,len(history.get('partidos',[]))),len(headers)-1)
    sheet.set_column('A:A',24)
    sheet.set_column('B:C',17)
    sheet.set_column('D:E',30)
    sheet.set_column('F:K',19)
    sheet.set_column('L:M',16)
    sheet.set_column('N:O',36)
    sheet.set_column('P:Q',17)
    sheet.set_column('R:S',27)
    sheet.set_column('T:U',24)
    sheet.set_column('V:X',18,wb.add_format({'num_format':'0.00'}))
    sheet.set_column('Y:Z',29)
    sheet.set_column('AA:AA',48)
    summary=wb.add_worksheet('Resumen')
    summary.write(0,0,'Bato Picks 2.4.5 — historial de pronósticos y cuotas prepartido',title)
    summary.set_column('A:A',36)
    summary.set_column('B:B',24)
    stats = {'Total registrados':len(history.get('partidos',[])),
             'Acertados':sum(x.get('estado')=='ACERTADO' for x in history.get('partidos',[])),
             'Fallados':sum(x.get('estado')=='FALLADO' for x in history.get('partidos',[])),
             'Pendientes':sum(x.get('estado')=='PENDIENTE' for x in history.get('partidos',[]))}
    for i,(name,value) in enumerate(stats.items(),2):
        summary.write(i,0,name)
        summary.write_number(i,1,value)
    summary.write(8,0,'Porcentaje de aciertos entre resueltos')
    summary.write_formula(8,1,'=IFERROR(B4/(B4+B5),0)',wb.add_format({'num_format':'0.0%'}))
    summary.write(11,0,'ND significa que el proveedor no confirmó el dato. No equivale a cero tarjetas o goles.')
    summary.write(13,0,'Cuotas 1X2: se guardan solo si estuvieron disponibles antes del inicio. No modifican las probabilidades.')
    summary.write(14,0,'Las cuotas son una observación prepartido, NO necesariamente cuotas de cierre.')
    summary.write(15,0,'Origen según cada fila: Football-Data.co.uk o The Odds API. Verifica las licencias antes de redistribuir.')
    summary.set_row(11,40)
    wb.close()
    return target

if __name__ == '__main__':
    print(export())
