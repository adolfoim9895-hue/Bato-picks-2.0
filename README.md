# Parche Bato Picks 2.4.6 — cobertura de cuotas

Este paquete corrige la validación para permitir cuotas de **The Odds API** amplía la ventana prepartido de 48 a 72 horas y mejora las coincidencias de nombres de equipos alemanes (Magdeburg, Nürnberg, Schalke y Arminia Bielefeld). Conserva la limitación de hasta 4 ligas por ejecución, la fuente existente y el historial intacto.

**PASO IMPRESCINDIBLE:** en GitHub > Settings > Secrets and variables > Actions > Repository secrets, verifica que exista un secreto llamado exactamente `ODDS_API_KEY`. No compartas su valor.

Si ya creaste una variable `ODDS_LOOKAHEAD_HOURS` en Actions > Variables, cámbiala a `72` o elimínala para tomar el nuevo valor predeterminado. Una variable explícita de `48` anula el cambio.

No se garantizan cuotas para todos los partidos. Para diagnóstico: abre `data/predictions.json` tras una publicación y busca `cobertura > cuotas_1x2 > respaldo`, donde `aviso`, `ligas_consultadas` y `con_cuotas` indican si se invocó el respaldo. No copies ni compartas claves.

Tras subir los archivos conservando sus rutas, ejecuta el workflow manualmente y verifica que termine en verde. Evita subir `data/historial.json` desde un ZIP anterior; no está en este paquete.

# Bato Picks 2.4.5 — Cuotas 1X2 con fuente de respaldo

Actualización desde **2.4.4**. Mantiene los siete días, filtro múltiple por marcador, probabilidades, historial y Excel.

## Actualizar desde tu Samsung

1. Descomprime `Bato_Picks_2_4_5_respaldo_cuotas.zip` y sube todos sus archivos conservando carpetas y nombres en el repositorio actual `Bato-picks-2.0`.
2. **No borres ni reemplaces `data/historial.json`.** El parche no lo contiene.
3. Obtén una clave gratuita en https://the-odds-api.com/ .
4. GitHub → Settings → Secrets and variables → Actions → New repository secret. Nombre exacto `ODDS_API_KEY`, valor: tu clave (privada).
5. Si ya subiste el parche antes de guardar la clave, entra a Actions y ejecuta `Actualizar Bato Picks 2.4.5 y publicar` con Run workflow.
6. Revisa que termine en verde y abre la web con Chrome (incógnito si la versión anterior está en caché).

Si no configuras `ODDS_API_KEY`, seguirá funcionando Football-Data.co.uk sin cuotas adicionales.

## Control de consumo gratuito

- Consulta solo una región (`eu`) y un mercado (`h2h`, 1X2) por liga, con coste habitual de un crédito por petición de liga cuando hay cuotas.
- Por defecto hasta **4 ligas por ejecución** y solo partidos que inician dentro de **72 horas**.
- Dos actualizaciones diarias x cuatro ligas x 30 días = hasta 240 peticiones mensuales; cuentas con 500 créditos gratis al mes según proveedor, y las ejecuciones manuales también consumen.
- Variables opcionales de GitHub Actions: `MAX_ODDS_API_LEAGUES=4` (0–10), `ODDS_LOOKAHEAD_HOURS=72` (1–168).
- Se reutilizan las cuotas congeladas ya almacenadas; no se cobran peticiones repetidas para encuentros que ya tienen cuota.
- Solo se combinan resultados de un mismo partido y una misma casa; si falta identificación confiable o alguna de las tres cuotas, se muestra «No disponible».
- El proveedor gratuito NO entrega cuotas históricas pasadas. Se guarda automáticamente la primera observación prepartido con proveedor, casa y fecha.
- Las cuotas NO alteran las probabilidades del modelo. Comprueba por separado suspendidos/reanudados y la licencia del proveedor antes de monetizar o redistribuir.

## Archivos modificados

`scripts/odds_fallback.py`, `scripts/update.py`, `scripts/export_history.py`, `app.js`, `sw.js`, `.github/workflows/publicar.yml`, `.env.example`, `tests/test_odds_fallback.py`, `README.md`.

No publiques tu clave en mensajes, capturas ni JavaScript.

---

## Cómo se calcula la confianza estadística

- El modelo calcula goles esperados con Poisson independiente, promedios casa/fuera, forma y Elo. La lista H2H es **descriptiva** y no altera porcentajes sin validación.
- **Alta (ESTADÍSTICA):** el local debe tener P(victoria) ≥75%; al menos 55 partidos de liga previos, 8 de cada equipo y 5 del local en casa / visitante fuera; y la validación **walk-forward** debe incluir al menos 25 favoritos anteriores con P≥75%, frecuencia observada de victoria ≥70% y diferencia absoluta entre frecuencia y predicción media ≤10 puntos porcentuales. Son **criterios de evaluación**, no garantías ni un porcentaje de «confianza» inventado. Si falta evidencia suficiente, permanece como media.
- **Media (ESTADÍSTICA):** local con probabilidad calculada mayor que la de cada uno de los demás resultados, pero que no supera los requisitos de alta. Sin mínimo de 60%.
- **DATOS INSUFICIENTES:** faltan resultados anteriores de la liga para calcular un favorito del modelo. Los encuentros donde el local no es el resultado más probable se listan como «No favorito local».
- **Verificación contextual, separada de la clasificación:** aun en categoría alta, lesiones, sanciones, alineaciones y rotaciones pueden aparecer como **NO VERIFICADAS**. Si la búsqueda opcional señala una noticia, la muestra como posible riesgo por comprobar, no como lesión confirmada. Esos avisos **no fuerzan la confianza media**, ni modifican arbitrariamente las probabilidades.
- Se muestra el número de partidos históricos comprobados, tasa observada, diferencia de calibración, Brier e intervalo Wilson 95%. Datos sintéticos se usan **solo en tests**, jamás en la app publicada.

**Limitaciones:** no se proporciona evidencia de que este modelo esté calibrado para todas las ligas. Los criterios de alta necesitan bastantes favoritos históricos y podrían no cumplirse en algunas temporadas o torneos. El historial gratuito de football-data.org puede ser limitado; OpenLigaDB permite intentar dos temporadas previas. La IA no comprueba por sí sola que no existan bajas. Los valores de Transfermarkt siguen marcados **NO VERIFICADOS**; no se hace scraping prohibido.

## Archivos y automatización

El proyecto conserva su estructura original. Entre sus archivos se encuentran:

```text
.github/workflows/publicar.yml
.github/workflows/tests.yml
.env.example
.gitignore
LICENSE
README.md
app.js
styles.css
index.html
sw.js
manifest.webmanifest
icon.svg
icon-192.png
icon-512.png
data/predictions.json
scripts/backtest.py
scripts/model.py
scripts/providers.py
scripts/research.py
scripts/update.py
scripts/validate_data.py
tests/test_model.py
tests/test_pipeline.py
```

`publicar.yml` hace checkout, restaura caché, ejecuta tests, descarga los resultados, calcula pronósticos, valida el JSON, crea `_site` sin secretos y lo despliega a Pages. `tests.yml` repite tests en pushes y pull requests. El frontend solo lee `data/predictions.json`. Si fallan las APIs se informa del fallo; caché anterior de menos de 36 h, si existe, se marca degradada.

## Pruebas disponibles

Con Python 3.12+ y Node.js:

```bash
python -m unittest discover -s tests -v
python scripts/validate_data.py
node --check app.js
node --check sw.js
python -m http.server 8000
```

Entra a `http://localhost:8000` para ver la interfaz. El proyecto **no requiere paquetes externos de Python ni npm**. Los tests usan datos de prueba y no requieren red, secretos ni pagos.

**Pruebas efectuadas en la preparación del ZIP:** tests unitarios y de integración con respuestas simuladas, comprobación de que alta existe sin OpenAI, backtest matemático con historial sintético, validación del JSON inicial, sintaxis JS y revisión de estructura de workflows. **No se ha comprobado una publicación real de GitHub Pages ni consultas autenticadas a los proveedores** desde este entorno. La primera ejecución en tu repositorio será la prueba real de red, límites de API, permisos y publicación.

## Errores frecuentes

- **Sin partidos:** abre Actions y mira `errores_proveedores` y `cobertura` en el registro o `data/predictions.json` publicado. OpenLigaDB cubre ligas concretas y el filtro exige historial; no es una falla si no hay picks.
- **HTTP 401/403:** token incorrecto o competición no incluida en tu plan. Puedes omitir Football-Data y seguir con OpenLigaDB.
- **Pages no aparece:** selecciona GitHub Actions en Settings → Pages y ejecuta el workflow manualmente. Asegúrate de subir también `.github/workflows`.
- **Confianza alta vacía:** con pocas predicciones históricas no se valida. No se debe forzar alta artificialmente.
- **Claves filtradas:** nunca las subas al repositorio. Si una clave se publica por accidente, revócala inmediatamente y crea una nueva.

## Licencias y fuentes

Código del proyecto bajo su `LICENSE`. Los derechos de resultados y escudos pertenecen a sus titulares. [OpenLigaDB](https://www.openligadb.de/en/terms-of-use) utiliza Open Database License (ODbL 1.0); su atribución está indicada en la interfaz. Respeta los términos y límites de cada proveedor. Las noticias citadas no deben interpretarse como confirmación médica o deportiva sin consultar la fuente primaria.


## 2.2 · Historial automático y Excel

- Se guarda el primer pronóstico emitido **antes del partido** en `data/historial.json`. No se cambia retrospectivamente el porcentaje ni se agrega un partido que no fue pronosticado antes del inicio.
- El workflow registra el historial en el repositorio mediante un commit de `github-actions[bot]`. Requiere `contents: write` y, si las políticas del repositorio restringen el `GITHUB_TOKEN`, habilitar permisos de escritura para Actions.
- Después de un marcador final verificado, ACERTADO significa que ganó el local; FALLADO significa empate o derrota. Partidos todavía pendientes, suspendidos o pospuestos **no cuentan como fallos**.
- El reporte `data/historial.xlsx` se genera con XlsxWriter y se publica en GitHub Pages con un enlace de descarga. Incluye liga, equipos, fecha/hora Tijuana, pronóstico y porcentajes originales, descanso, resultado final, minutos de goles y expulsiones cuando estén disponibles.
- Las tarjetas rojas / goles individuales **no están garantizados en el plan gratuito** de football-data.org. El sistema indica «No disponible» si la fuente no suministra eventos; **no inventa un 0**.
- `OpenLigaDB` ofrece minutos de gol en las competiciones que los registran; no ofrece rojas verificables con el esquema actual.
- Las estadísticas sólo comienzan a acumularse desde el primer despliegue de esta versión. Los pronósticos de versiones anteriores no se reconstruyen.
- El informe se renueva con cada ejecución programada (dos veces por día) y puede ejecutarse manualmente mediante Actions. No es una actualización en tiempo real.
- Requiere instalar `XlsxWriter` en el runner de GitHub, ya incluido en el workflow.


## Cuotas 1X2 prepartido (v2.3)

- Bato Picks consulta el archivo público de **próximos partidos** de [Football-Data.co.uk](https://www.football-data.co.uk/matches.php) cuando GitHub Actions se ejecuta, **sin nueva API Key**. El proveedor publica principalmente partidos de ligas europeas con cierta periodicidad; no cubre todos los encuentros, y puede no haber cuota en el momento de la ejecución.
- Una coincidencia exige: misma división (`Div`), misma fecha UK, mismos equipos y los tres valores 1/X/2 positivos de una única casa (prioridad Bet365; luego media, Pinnacle, William Hill o Bwin). Si no hay coincidencia única, aparece «No disponible».
- **El motor probabilístico no lee las cuotas.** No cambian el porcentaje, filtros, marcadores probables, ni la categoría de confianza.
- Las cuotas se muestran en tarjetas y en el historial. Se guarda la primera terna válida capturada **antes del inicio** con la fecha UTC de consulta y proveedor. Si al publicar el pronóstico faltaban cuotas, otra ejecución puede rellenarlas solo antes del inicio. Jamás se sobreescriben después ni se atribuyen retroactivamente.
- Son cotizaciones de una captura prepartido; **no se presentan como cuotas de cierre**. Para odds históricas completas y de cierre necesitarías otra fuente/licencia.
- CSV fuente: `https://www.football-data.co.uk/fixtures.csv` (respaldo: `https://football-data.co.uk/matches/resources/fixtures.csv`). Su reutilización, redistribución pública o monetización requiere verificar los términos del proveedor.
- Al bajar el Excel verás `Cuota local (1)`, `Cuota empate (X)`, `Cuota visitante (2)`, `Casa / referencia`, `Fecha consulta cuota (UTC)` y URL de la fuente.
- Para quienes ya tienen historial de Bato Picks 2.2: **NO borren `data/historial.json`** al actualizar. El archivo incluye los pronósticos registrados y no se reemplaza por el historial vacío del ZIP.


## Bato Picks 2.4.2 — Solo favoritos locales, sin otros filtros de entrada

- Se analizan **todos los partidos programados en los próximos siete días** que devuelvan las API configuradas; se conservan los únicos favoritos locales, sin mínimo porcentual.
- **Único filtro de selección:** la probabilidad del local calculada por el modelo es estrictamente mayor que la de empate **y** que la de victoria visitante. No hay mínimos de 60%, 40% ni cantidad de encuentros por equipo/estadio para entrar.
- Con alguna información histórica de liga, el motor usa promedios suavizados aunque no haya partidos previos de un equipo; añade una **advertencia de muestra limitada**. Una predicción con muy poca información no debe interpretarse como confiable.
- Cuando no hay **ningún resultado previo en la liga**, no existe base para estimar un favorito del modelo; se mantiene visible en «Partidos sin pronóstico», sin porcentajes inventados. Los partidos no favoritos también aparecen allí.
- El resto queda igual: cuotas 1X2 cuando existan, historial automático, Excel, etiquetas alta/media por validación. No se añaden ligas no disponibles en las APIs actuales.
- No sobreescribas `data/historial.json` si ya tiene registros; conserva la versión existente de GitHub. **No incluyas `data/historial.json` en la subida de solo cambios.**


## Semana móvil (2.4.2)

Se muestra hoy más los siguientes seis días (America/Tijuana); cada día avanza una fecha tras la próxima ejecución programada. No se aplica el mínimo del 60%: solo local más probable que empate y visita. El historial y el Excel acumulados se conservan. El navegador también limita a siete días aunque conserve datos antiguos en caché.


## Bato Picks 2.4.7: competiciones UEFA sin nuevas suscripciones

- **Champions League**: se consulta por Football-Data.org, código `CL`, cubierto por el plan gratuito existente (requiere `FOOTBALL_DATA_TOKEN` ya configurado).
- **Europa League** y **Conference League**: se consultan por OpenLigaDB sin clave nueva. Para la temporada 2026/27 los identificadores públicos son `uel2026` y `uecl2026`; el programa adapta la temporada automáticamente. OpenLigaDB es una fuente comunitaria, su cobertura puede ser incompleta.
- El calendario **sigue limitado a hoy + seis días**, y sólo muestra los partidos cuyo favorito sea local según el modelo, sin umbral porcentual fijo. Cuando falte historial suficiente, queda en «Partidos sin pronóstico».
- Las cuotas UEFA se intentan completar por `The Odds API` **sólo si ya tienes `ODDS_API_KEY`**. Sigue vigente el presupuesto de hasta cuatro competiciones por ejecución y la ventana de 72 horas. No se garantiza precio para cada partido, ni se modifican las probabilidades con las cuotas.
- Los pronósticos de competiciones europeas indican que **ganar en 90 minutos no es lo mismo que clasificarse**; especialmente importante en eliminatorias con prórroga o penales. El historial debe distinguir los resultados a los 90 minutos de los marcadores tras prórroga si el proveedor los separa.
- Archivo `data/historial.json` **NO se incluye en el ZIP de actualización**. No lo borres ni lo reemplaces.

Se requiere atribución a OpenLigaDB y respeto a su licencia de datos ODbL 1.0. Para uso comercial, revisar las obligaciones de redistribución de bases derivadas y las licencias de los otros proveedores.
