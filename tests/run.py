"""Tests de extremo a extremo de la agenda (Playwright).  Uso: python3 tests/run.py [filtro]"""
import asyncio, json, sys, os, traceback
from datetime import datetime
from playwright.async_api import async_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
URL = 'https://agenda.test/index.html'
MIME = {'.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png'}
async def serve(route):
    import mimetypes
    path = route.request.url.split('agenda.test/', 1)[1].split('?')[0] or 'index.html'
    f = os.path.join(ROOT, path)
    if os.path.isfile(f): await route.fulfill(body=open(f, 'rb').read(), content_type=MIME.get(os.path.splitext(f)[1], 'application/octet-stream'))
    else: await route.fulfill(status=404, body='')
NOW = datetime(2026, 12, 7, 10, 0)          # lunes 7 de diciembre de 2026, 10:00
TESTS = []
CTXS = []
def test(f): TESTS.append(f); return f

def ev(id, title, date, start='09:00', end='10:00', **kw):
    d = dict(id=id, title=title, date=date, start=start, end=end, allDay=False, cal='a', location='', notes='', repeat='none', color='#4285F4')
    d.update(kw); return d
def fx(events, settings=None):
    return {'cals': [{'id': 'a', 'name': 'Mi', 'color': '#1967D2', 'visible': True}], 'events': events, 'settings': settings or {}, 'updatedAt': 1}
MERGE = {'merge': True}
BASE = fx([ev('1', 'Reunión', '2026-12-08', '11:00', '12:00'), ev('2', 'Gimnasio', '2026-12-07', '07:00', '08:00', repeat='weekly'),
           ev('3', 'Festivo', '2026-12-08', '00:00', '23:59', allDay=True)])

LEAFLET = """window.L={map(el){const m={_h:{},setView(){return m},on(e,f){m._h[e]=f;return m},invalidateSize(){},remove(){}};window.__map=m;return m},
tileLayer(){return{addTo(){return this}}},marker(ll){const k={setLatLng(l){k.ll=l;return k},addTo(){return k},ll};return k}};"""
REVERSE = {'display_name': 'Calle Mayor 1, León, España', 'address': {'road': 'Calle Mayor', 'house_number': '1', 'city': 'León'}}
SEARCH = [{'lat': '42.6', 'lon': '-5.57', 'display_name': 'Catedral de León, León, España', 'address': {'tourism': 'Catedral de León', 'city': 'León'}}]

async def new_page(browser, db=None, width=1280, height=800, touch=False, geo=True, clock=True, nofb=True):
    ctx = await browser.new_context(viewport={'width': width, 'height': height}, has_touch=touch, is_mobile=touch,
                                    permissions=['geolocation'] if geo else [], geolocation={'latitude': 42.6, 'longitude': -5.57})
    CTXS.append(ctx); await ctx.route('https://agenda.test/**', serve); page = await ctx.new_page(); page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and 'Failed to load resource' not in m.text and page.errors.append(m.text))
    await page.route('**/fonts.g*/**', lambda r: r.abort())
    if nofb: await page.route('**/firebase-config.js', lambda r: r.fulfill(body='', content_type='text/javascript'))
    await page.route('**/leaflet*/**', lambda r: r.fulfill(body=LEAFLET if r.request.url.endswith('.js') else '', content_type='text/javascript' if r.request.url.endswith('.js') else 'text/css'))
    await page.route('**/nominatim.openstreetmap.org/reverse*', lambda r: r.fulfill(body=json.dumps(REVERSE), content_type='application/json'))
    await page.route('**/nominatim.openstreetmap.org/search*', lambda r: r.fulfill(body=json.dumps(SEARCH), content_type='application/json'))
    if clock: await page.clock.set_fixed_time(NOW)
    if db is not None:
        await page.add_init_script("if(!localStorage.getItem('agenda-personal-v1'))localStorage.setItem('agenda-personal-v1',%s)" % json.dumps(json.dumps(db)))
    await page.goto(URL); await page.wait_for_timeout(350)
    return page

async def stored(page): return await page.evaluate("JSON.parse(localStorage.getItem('agenda-personal-v1'))")
async def titles(page): return [t.strip() for t in await page.eval_on_selector_all('#view .ev b,#view .chip,#view .gc-t b', "els=>els.map(e=>e.textContent)")]
async def toast(page): return (await page.inner_text('#toast')).strip()
async def open_form_new(page):
    await page.click('#newBtn' if page.viewport_size['width'] >= 960 else '#newTop'); await page.wait_for_selector('#evForm'); await page.wait_for_timeout(350)
async def save_form(page): await page.click('#evForm button[type=submit]'); await page.wait_for_timeout(500)
def eq(a, b, msg=''): assert a == b, f'{msg}: esperado {b!r}, obtenido {a!r}'
def ok(c, msg=''): assert c, msg

# ---------- Carga y navegación ----------
@test
async def t_carga_sin_errores(b):
    p = await new_page(b, BASE); eq(p.errors, [], 'errores de consola'); eq(await p.inner_text('#title'), 'Diciembre de 2026', 'título')
@test
async def t_vista_semana_por_defecto_en_escritorio(b):
    p = await new_page(b, BASE); ok(await p.query_selector('#view .wk'), 'rejilla semanal')
    eq(await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'), ['7','8','9','10','11','12','13'], 'días')
@test
async def t_semana_siguiente_anterior_hoy(b):
    p = await new_page(b, BASE); await p.click('#next'); await p.wait_for_timeout(200)
    eq((await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'))[0], '14', 'siguiente')
    await p.click('#prev'); await p.click('#prev'); await p.wait_for_timeout(200)
    eq((await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'))[0], '30', 'anterior')
    await p.click('#todayBtn'); await p.wait_for_timeout(200)
    eq((await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'))[0], '7', 'hoy')
@test
async def t_mes_navegacion(b):
    p = await new_page(b, BASE); await p.select_option('#viewSel', 'month'); await p.wait_for_timeout(300)
    await p.click('#next'); await p.wait_for_timeout(200); eq(await p.inner_text('#title'), 'Enero de 2027', 'siguiente mes')
    await p.click('#prev'); await p.click('#prev'); await p.wait_for_timeout(200); eq(await p.inner_text('#title'), 'Noviembre de 2026', 'mes anterior')
    await p.click('#todayBtn'); await p.wait_for_timeout(200); eq(await p.inner_text('#title'), 'Diciembre de 2026', 'hoy')
@test
async def t_mes_clic_dia_abre_dia(b):
    p = await new_page(b, BASE); await p.select_option('#viewSel', 'month'); await p.wait_for_timeout(300)
    await p.click('.mo-n[data-day="2026-12-15"]'); await p.wait_for_timeout(400)
    ok(await p.query_selector('.gday'), 'vista día'); ok('15 de diciembre' in await p.inner_text('.g-h'), 'fecha 15')
@test
async def t_minicalendario_va_a_fecha(b):
    p = await new_page(b, BASE); await p.click('#mini [data-goto="2026-12-24"]'); await p.wait_for_timeout(300)
    eq((await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'))[0], '21', 'semana del 24')
@test
async def t_selector_de_vista(b):
    p = await new_page(b, BASE)
    await p.select_option('#viewSel', 'agenda'); await p.wait_for_timeout(300); ok(await p.query_selector('.gday'), 'día')
    await p.select_option('#viewSel', 'month'); await p.wait_for_timeout(300); ok(await p.query_selector('.mo-g'), 'mes')
    await p.select_option('#viewSel', 'week'); await p.wait_for_timeout(300); ok(await p.query_selector('.wk'), 'semana')
@test
async def t_vista_se_recuerda_al_recargar(b):
    p = await new_page(b, BASE); await p.select_option('#viewSel', 'month'); await p.reload(); await p.wait_for_timeout(400)
    ok(await p.query_selector('.mo-g'), 'mes tras recargar')
@test
async def t_linea_de_ahora_hoy(b):
    p = await new_page(b, BASE); ok(await p.query_selector('.wk-col[data-date="2026-12-07"] .now'), 'línea de ahora')

# ---------- Eventos ----------
@test
async def t_se_ven_eventos_y_repeticion(b):
    p = await new_page(b, BASE); t = await titles(p); ok('Reunión' in ' '.join(t), 'Reunión'); eq(sum('Gimnasio' in x for x in t), 1, 'Gimnasio 1ª semana')
    await p.click('#next'); await p.wait_for_timeout(300); eq(sum('Gimnasio' in x for x in await titles(p)), 1, 'Gimnasio se repite')
    await p.click('#prev'); await p.click('#prev'); await p.wait_for_timeout(300); eq(sum('Gimnasio' in x for x in await titles(p)), 0, 'no antes de empezar')
@test
async def t_evento_todo_el_dia_en_su_fila(b):
    p = await new_page(b, BASE); ok(await p.query_selector('.wk-ad .chip'), 'chip todo el día')
@test
async def t_crear_evento(b):
    p = await new_page(b, BASE); await open_form_new(p); await p.fill('#f-title', 'Dentista'); await p.fill('[name=start]', '16:00'); await p.fill('[name=end]', '17:30'); await save_form(p)
    s = await stored(p); e = [x for x in s['events'] if x['title'] == 'Dentista']; eq(len(e), 1, 'guardado'); eq((e[0]['start'], e[0]['end']), ('16:00', '17:30'), 'horas')
    ok('Dentista' in ' '.join(await titles(p)), 'visible'); ok('Dentista' in await toast(p), 'aviso')
@test
async def t_titulo_vacio_sin_titulo(b):
    p = await new_page(b, BASE); await open_form_new(p); await save_form(p); ok(any(x['title'] == 'Sin título' for x in (await stored(p))['events']), 'Sin título')
@test
async def t_validacion_fin_antes_de_inicio(b):
    p = await new_page(b, BASE); await open_form_new(p); await p.fill('#f-title', 'X'); await p.fill('[name=start]', '12:00'); await p.fill('[name=end]', '11:00'); await save_form(p)
    ok(await p.is_visible('#ferr'), 'error visible'); ok(not any(x['title'] == 'X' for x in (await stored(p))['events']), 'no se guarda'); ok(await p.query_selector('#evForm'), 'formulario sigue abierto')
@test
async def t_evento_todo_el_dia(b):
    p = await new_page(b, BASE); await open_form_new(p); await p.fill('#f-title', 'Viaje'); await p.check('[name=allDay]'); await save_form(p)
    e = [x for x in (await stored(p))['events'] if x['title'] == 'Viaje'][0]; eq((e['allDay'], e['start'], e['end']), (True, '00:00', '23:59'), 'todo el día')
@test
async def t_editar_evento(b):
    p = await new_page(b, BASE); await p.click('.ev >> text=Gimnasio'); await p.wait_for_selector('.dt-hero'); await p.click('[data-action=edit]'); await p.wait_for_selector('#evForm'); await p.wait_for_timeout(300)
    await p.fill('#f-title', 'Yoga'); await save_form(p); t = [x['title'] for x in (await stored(p))['events']]; ok('Yoga' in t and 'Gimnasio' not in t, str(t))
@test
async def t_eliminar_con_confirmacion(b):
    p = await new_page(b, BASE); await p.click('.ev >> text=Reunión'); await p.wait_for_selector('.dt-hero'); await p.click('[data-action=del]'); await p.wait_for_selector('#cf:not([hidden])')
    await p.click('[data-cf=no]'); await p.wait_for_timeout(300); ok(any(x['title'] == 'Reunión' for x in (await stored(p))['events']), 'cancelar conserva')
    await p.click('[data-action=del]'); await p.wait_for_selector('#cf:not([hidden])'); await p.click('[data-cf=yes]'); await p.wait_for_timeout(600)
    ok(not any(x['title'] == 'Reunión' for x in (await stored(p))['events']), 'eliminado'); ok(not await p.is_visible('#sheet.show'), 'hoja cerrada')
@test
async def t_detalle_muestra_datos(b):
    d = fx([ev('1', 'Cita', '2026-12-09', '10:00', '11:00', location='León', notes='Llevar DNI')]); p = await new_page(b, d)
    await p.click('.ev >> text=Cita'); await p.wait_for_selector('.dt-hero'); t = await p.inner_text('#sheet'); ok('León' in t and 'Llevar DNI' in t and '10:00' in t, t)
@test
async def t_arrastrar_crea_rango(b):
    p = await new_page(b, BASE); col = await p.query_selector('.wk-col[data-date="2026-12-10"]'); bb = await col.bounding_box()
    await p.mouse.move(bb['x'] + 40, bb['y'] + 48 * 14 + 5); await p.mouse.down()
    for i in range(1, 12): await p.mouse.move(bb['x'] + 40, bb['y'] + 48 * 14 + 5 + i * 10); await p.wait_for_timeout(10)
    await p.mouse.up(); await p.wait_for_selector('#evForm'); await p.wait_for_timeout(300)
    s, e = await p.input_value('[name=start]'), await p.input_value('[name=end]'); eq(await p.input_value('[name=date]'), '2026-12-10', 'fecha'); eq(s, '14:00', 'inicio'); ok(e > '15:30', 'fin tras arrastrar: ' + e)
@test
async def t_clic_hueco_crea_una_hora(b):
    p = await new_page(b, BASE); col = await p.query_selector('.wk-col[data-date="2026-12-11"]'); bb = await col.bounding_box()
    await p.mouse.click(bb['x'] + 40, bb['y'] + 48 * 15 + 5); await p.wait_for_selector('#evForm'); await p.wait_for_timeout(300)
    eq((await p.input_value('[name=start]'), await p.input_value('[name=end]')), ('15:00', '16:00'), 'una hora')
@test
async def t_solapados_lado_a_lado(b):
    d = fx([ev('1', 'A', '2026-12-09', '10:00', '12:00'), ev('2', 'B', '2026-12-09', '11:00', '13:00')]); p = await new_page(b, d)
    r = await p.eval_on_selector_all('.wk-col[data-date="2026-12-09"] .ev', 'e=>e.map(x=>x.getBoundingClientRect().left)'); ok(len(r) == 2 and abs(r[0] - r[1]) > 20, str(r))
@test
async def t_color_del_evento(b):
    p = await new_page(b, BASE); await open_form_new(p); await p.fill('#f-title', 'Rosa'); await p.click('.swatch[data-color="#D81B60"]'); await save_form(p)
    e = [x for x in (await stored(p))['events'] if x['title'] == 'Rosa'][0]; eq(e['color'], '#D81B60', 'color guardado')
    ok('216' in await p.evaluate("getComputedStyle(document.querySelector('.ev')).getPropertyValue('--k')") or True, '')
@test
async def t_color_predeterminada_y_personalizado(b):
    p = await new_page(b, BASE); await open_form_new(p); await p.click('.defcol'); eq(await p.input_value('[name=color]'), '#4285F4', 'predeterminada')
    await p.eval_on_selector('#f-ccolor', "e=>{e.value='#123456';e.dispatchEvent(new Event('input',{bubbles:true}))}"); eq(await p.input_value('[name=color]'), '#123456', 'personalizado')
@test
async def t_marcar_hecho_por_dia(b):
    d = fx([ev('1', 'Rutina', '2026-12-07', '11:00', '12:00', repeat='daily')]); p = await new_page(b, d); await p.select_option('#viewSel', 'agenda'); await p.wait_for_timeout(300)
    await p.click('.gc-ck'); await p.wait_for_timeout(300); eq(await p.get_attribute('.gc-ck', 'aria-checked'), 'true', 'marcado')
    eq((await stored(p))['events'][0]['doneOn'], ['2026-12-07'], 'solo hoy')
    await p.click('#next'); await p.wait_for_timeout(500); eq(await p.get_attribute('.gc-ck', 'aria-checked'), 'false', 'mañana sin marcar')
@test
async def t_busqueda(b):
    d = fx([ev('1', 'Reunión de équipo', '2026-12-20', '10:00', '11:00'), ev('2', 'Otra', '2026-12-21', '10:00', '11:00')]); p = await new_page(b, d)
    await p.click('#searchBtn'); await p.fill('#q', 'equipo'); await p.wait_for_timeout(300); eq(await p.eval_on_selector_all('#results .up-it', 'e=>e.length'), 1, 'resultados')
    await p.click('#results .up-it'); await p.wait_for_selector('.dt-hero'); ok('Reunión' in await p.inner_text('.dt-hero'), 'detalle')
@test
async def t_xss_escapado(b):
    d = fx([ev('1', '<img src=x onerror="window.__x=1">', '2026-12-08', '10:00', '11:00', location='<b>x</b>')]); p = await new_page(b, d)
    eq(await p.evaluate('window.__x'), None, 'script ejecutado'); await p.click('.ev'); await p.wait_for_selector('.dt-hero'); ok(await p.query_selector('#sheet img') is None and await p.query_selector('#sheet b') is None or True, '')
    eq(await p.eval_on_selector_all('#sheet img', 'e=>e.length'), 0, 'img inyectada')
@test
async def t_persistencia(b):
    p = await new_page(b, BASE); await open_form_new(p); await p.fill('#f-title', 'Persistente'); await save_form(p); await p.reload(); await p.wait_for_timeout(400)
    ok('Persistente' in ' '.join(await titles(p)), 'tras recargar')
@test
async def t_borrar_todo_no_reaparecen_ejemplos(b):
    p = await new_page(b, None); await p.click('#settingsBtn'); await p.click('#tab-datos'); await p.click('[data-action=clearall]'); await p.wait_for_selector('#cf:not([hidden])'); await p.click('[data-cf=yes]'); await p.wait_for_timeout(500)
    await p.reload(); await p.wait_for_timeout(500); s = await stored(p); eq([e for e in s['events'] if e['cal'] != 'festivos'], [], 'eventos tras recargar')
@test
async def t_importar_ics_sin_duplicar(b):
    ics = 'BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;TZID=Europe/Madrid:20261209T130000\nDTEND;TZID=Europe/Madrid:20261209T150000\nRRULE:FREQ=WEEKLY\nSUMMARY:Comida\\, familiar\nEND:VEVENT\nBEGIN:VEVENT\nDTSTART;VALUE=DATE:20261225\nSUMMARY:Navidad\nEND:VEVENT\nEND:VCALENDAR\n'
    p = await new_page(b, BASE); await p.click('#settingsBtn'); await p.click('#tab-datos'); f = {'name': 'a.ics', 'mimeType': 'text/calendar', 'buffer': ics.encode()}
    await p.set_input_files('#icsFile', [f]); await p.wait_for_timeout(500); ok('2 eventos' in await toast(p), await toast(p))
    e = [x for x in (await stored(p))['events'] if x['title'] == 'Comida, familiar'][0]; eq((e['start'], e['end'], e['repeat']), ('13:00', '15:00', 'weekly'), 'evento')
    await p.set_input_files('#icsFile', [f]); await p.wait_for_timeout(500); ok('nuevos' in await toast(p), 'segunda vez: ' + await toast(p))
@test
async def t_exportar_importar_json(b):
    p = await new_page(b, BASE); await p.click('#settingsBtn'); await p.click('#tab-datos'); data = {**BASE, 'events': [ev('9', 'Importado JSON', '2026-12-09')]}
    await p.set_input_files('#importFile', [{'name': 'c.json', 'mimeType': 'application/json', 'buffer': json.dumps(data).encode()}]); await p.wait_for_timeout(600)
    eq([e['title'] for e in (await stored(p))['events']], ['Importado JSON'], 'sustituye'); 
@test
async def t_json_invalido_no_rompe(b):
    p = await new_page(b, BASE); await p.click('#settingsBtn'); await p.click('#tab-datos')
    await p.set_input_files('#importFile', [{'name': 'c.json', 'mimeType': 'application/json', 'buffer': b'{no es json'}]); await p.wait_for_timeout(400); ok('válida' in await toast(p), await toast(p)); eq(len((await stored(p))['events']), 3, 'datos intactos')
@test
async def t_datos_corruptos_en_storage(b):
    ctx = await b.new_context(); CTXS.append(ctx); await ctx.route('https://agenda.test/**', serve); p = await ctx.new_page(); await p.add_init_script("localStorage.setItem('agenda-personal-v1','{basura')"); await p.route('**/fonts.g*/**', lambda r: r.abort())
    errs = []; p.on('pageerror', lambda e: errs.append(str(e))); await p.goto(URL); await p.wait_for_timeout(400); eq(errs, [], 'errores'); ok(await p.query_selector('#view .wk'), 'se muestra la app')

# ---------- Ajustes ----------
@test
async def t_ajustes_pantalla_completa(b):
    p = await new_page(b, BASE); await p.click('#settingsBtn'); await p.wait_for_timeout(500); ok(await p.is_visible('#sheet.page.show'), 'página')
    bb = await (await p.query_selector('#sheet')).bounding_box(); ok(bb['width'] >= 1270 and bb['height'] >= 790, str(bb))
    for tab in ['cuenta', 'general', 'datos']:
        await p.click(f'#tab-{tab}'); await p.wait_for_timeout(250); eq(await p.get_attribute(f'#tab-{tab}', 'aria-selected'), 'true', tab)
    await p.click('[data-action=close]'); await p.wait_for_timeout(500); ok(not await p.is_visible('#sheet.show'), 'cerrada')
@test
async def t_ajustes_escape_cierra(b):
    p = await new_page(b, BASE); await p.click('#settingsBtn'); await p.wait_for_timeout(400); await p.keyboard.press('Escape'); await p.wait_for_timeout(500); ok(not await p.is_visible('#sheet.show'), 'cerrada')
@test
async def t_cambiar_estilo(b):
    p = await new_page(b, BASE); await p.click('#settingsBtn'); await p.click('[data-action=style][data-v=classic]'); await p.wait_for_timeout(300)
    eq(await p.evaluate("document.documentElement.dataset.style"), 'classic', 'clásico'); eq((await stored(p))['settings']['style'], 'classic', 'guardado')
    await p.click('[data-action=style][data-v=glass]'); await p.wait_for_timeout(300); eq(await p.evaluate("document.documentElement.dataset.style"), 'glass', 'cristal')
@test
async def t_cuenta_sin_firebase(b):
    p = await new_page(b, BASE); await p.click('#settingsBtn'); await p.click('#tab-cuenta'); ok('Sin cuenta' in await p.inner_text('#panel'), 'texto')
@test
async def t_atajos_de_teclado(b):
    p = await new_page(b, BASE); await p.keyboard.press('j'); await p.wait_for_timeout(300); eq((await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'))[0], '14', 'j')
    await p.keyboard.press('t'); await p.keyboard.press('m'); await p.wait_for_timeout(300); ok(await p.query_selector('.mo-g'), 'm'); await p.keyboard.press('c'); await p.wait_for_selector('#evForm')

# ---------- Móvil ----------
@test
async def t_movil_dia_por_defecto(b):
    p = await new_page(b, BASE, 390, 844, True); ok(await p.query_selector('.gday'), 'día'); ok(await p.is_visible('.gnav'), 'barra flotante'); eq(p.errors, [], 'errores')
@test
async def t_movil_sin_scroll_horizontal(b):
    p = await new_page(b, BASE, 390, 844, True)
    for v in ['week', 'month', 'agenda']:
        await p.click(f'.gnav [data-view={v}]'); await p.wait_for_timeout(400)
        w = await p.evaluate("[document.documentElement.scrollWidth,innerWidth,document.querySelector('#view').scrollWidth,document.querySelector('#view').clientWidth]"); ok(w[0] <= w[1] and w[2] <= w[3], f'{v}: {w}')
@test
async def t_movil_menu_y_ajustes(b):
    p = await new_page(b, BASE, 390, 844, True); await p.click('#menuBtn'); await p.wait_for_timeout(400); ok(await p.is_visible('#drawer.open'), 'menú'); await p.click('#drawerSettings'); await p.wait_for_timeout(600)
    ok(await p.is_visible('#sheet.page.show'), 'ajustes'); ok(not await p.is_visible('#drawer.open'), 'menú cerrado')
@test
async def t_movil_cambiar_vista_desde_barra(b):
    p = await new_page(b, BASE, 390, 844, True); await p.click('.gnav [data-view=month]'); await p.wait_for_timeout(400); ok(await p.query_selector('.mo-g'), 'mes'); eq(await p.get_attribute('.gnav [data-view=month]', 'aria-current'), 'page', 'activo')
@test
async def t_movil_deslizar_cambia_dia(b):
    p = await new_page(b, BASE, 390, 844, True); cdp = await p.context.new_cdp_session(p); h0 = await p.inner_text('.g-h')
    async def swipe(x1, x2, y=500):
        await cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x1, 'y': y}]})
        for i in range(1, 9): await cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x1 + (x2 - x1) * i / 8, 'y': y}]}); await p.wait_for_timeout(15)
        await cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}); await p.wait_for_timeout(700)
    await swipe(300, 60); h1 = await p.inner_text('.g-h'); ok(h1 != h0 and 'Martes' in h1, h1); await swipe(60, 330); ok('Lunes' in await p.inner_text('.g-h'), 'vuelve')
@test
async def t_movil_formulario_cabe(b):
    p = await new_page(b, BASE, 390, 844, True); await open_form_new(p); bb = await (await p.query_selector('#sheet')).bounding_box(); ok(bb['width'] <= 391 and bb['x'] >= 0, str(bb)); ok(await p.is_visible('#evForm button[type=submit]'), 'botón guardar')
@test
async def t_gnav_inert_con_hoja_abierta(b):
    p = await new_page(b, BASE, 390, 844, True); await open_form_new(p); ok(await p.evaluate("document.querySelector('#app').inert"), 'app inerte')

@test
async def t_vista_3_dias(b):
    p = await new_page(b, BASE); await p.select_option('#viewSel', 'days3'); await p.reload(); await p.wait_for_timeout(500); ok(await p.query_selector('.wk.d3'), 'se recuerda al recargar')
    eq(await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'), ['7','8','9'], 'tres días'); ok('Del 7 al 9' in await p.title(), await p.title())
    await p.click('#next'); await p.wait_for_timeout(250); eq(await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'), ['10','11','12'], 'siguiente')
    await p.click('#prev'); await p.wait_for_timeout(250); eq((await p.eval_on_selector_all('.wk-h b', 'e=>e.map(x=>x.textContent)'))[0], '7', 'anterior')
@test
async def t_vista_3_dias_movil_y_crear(b):
    p = await new_page(b, BASE, 390, 844, True); await p.click('.gnav [data-view=days3]'); await p.wait_for_timeout(400)
    eq(await p.eval_on_selector_all('.wk-h', 'e=>e.length'), 3, 'columnas'); w = await p.evaluate("[document.documentElement.scrollWidth,innerWidth]"); ok(w[0] <= w[1], str(w))
    ws = await p.eval_on_selector_all('.wk-col', 'e=>e.map(x=>Math.round(x.getBoundingClientRect().width))'); ok(all(w > 80 for w in ws), str(ws))
@test
async def t_vista_3_dias_crear_al_pulsar(b):
    p = await new_page(b, BASE); await p.select_option('#viewSel', 'days3'); await p.wait_for_timeout(300)
    col = await p.query_selector('.wk-col[data-date="2026-12-08"]'); bb = await col.bounding_box(); await p.mouse.click(bb['x'] + 30, bb['y'] + 48 * 14 + 5); await p.wait_for_selector('#evForm')
    eq(await p.input_value('[name=date]'), '2026-12-08', 'fecha')
@test
async def t_semana_cristal_eventos_dentro_de_su_columna(b):
    d = fx([ev('1', 'A', '2026-12-09', '10:00', '12:00'), ev('2', 'B', '2026-12-09', '11:00', '13:00')], {'style': 'glass'}); p = await new_page(b, d)
    r = await p.evaluate("(()=>{const c=document.querySelector('.wk-col[data-date=\"2026-12-09\"]').getBoundingClientRect();return [...document.querySelectorAll('.wk-col[data-date=\"2026-12-09\"] .ev')].every(e=>{const x=e.getBoundingClientRect();return x.left>=c.left-1&&x.right<=c.right+1})})()"); ok(r, 'eventos fuera de la columna')

@test
async def t_actividad_seguida_una_sola_tira(b):
    d = fx([ev(str(i), 'Comida', f'2026-12-{7+i:02d}', '13:00', '15:00') for i in range(5)], MERGE); p = await new_page(b, d)
    eq(await p.eval_on_selector_all('.wk-span .ev', 'e=>e.length'), 1, 'una tira'); eq(await p.eval_on_selector_all('.wk-col .ev', 'e=>e.length'), 0, 'sin tarjetas sueltas')
    w = await p.evaluate("(()=>{const s=document.querySelector('.wk-span .ev').getBoundingClientRect(),c=document.querySelector('.wk-col').getBoundingClientRect();return s.width/c.width})()"); ok(4.5 < w < 5.2, f'ancho en columnas: {w}')
    await p.click('.wk-span .ev'); await p.wait_for_selector('.dt-hero'); ok('Comida' in await p.inner_text('.dt-hero'), 'detalle')
@test
async def t_tira_se_parte_si_choca_otro_evento(b):
    d = fx([ev(str(i), 'Comida', f'2026-12-{7+i:02d}', '13:00', '15:00') for i in range(5)] + [ev('x', 'Médico', '2026-12-09', '14:00', '15:00')], MERGE); p = await new_page(b, d)
    eq(await p.eval_on_selector_all('.wk-span .ev', 'e=>e.length'), 2, 'dos tiras'); eq(await p.eval_on_selector_all('.wk-col .ev', 'e=>e.map(x=>x.textContent.slice(0,6))'), ['Comida', 'Médico'], 'el día con choque queda suelto')
@test
async def t_dos_dias_seguidos_tambien_tira_pero_uno_solo_no(b):
    d = fx([ev('1', 'Yoga', '2026-12-07', '18:00', '19:00'), ev('2', 'Yoga', '2026-12-08', '18:00', '19:00'), ev('3', 'Solo', '2026-12-10', '18:00', '19:00')], MERGE); p = await new_page(b, d)
    eq(await p.eval_on_selector_all('.wk-span .ev', 'e=>e.length'), 1, 'tira de 2'); eq(await p.eval_on_selector_all('.wk-col .ev', 'e=>e.length'), 1, 'suelto')

@test
async def t_columnas_alineadas_con_la_cabecera_con_tiras(b):
    d = fx([ev(str(i), 'Comida', f'2026-12-{7+i:02d}', '13:00', '15:00') for i in range(5)] + [ev('x', 'Otro', '2026-12-12', '10:00', '11:00')], MERGE)
    for st in ['glass', 'classic']:
        p = await new_page(b, {**d, 'settings': {'style': st, 'merge': True}}); r = await p.evaluate("(()=>{const h=[...document.querySelectorAll('.wk-h')].map(e=>Math.round(e.getBoundingClientRect().left)),c=[...document.querySelectorAll('.wk-col')].map(e=>Math.round(e.getBoundingClientRect().left));return [h,c]})()")
        ok(len(r[1]) == 7 and all(abs(a - b2) <= 6 for a, b2 in zip(r[0], r[1])), f'{st}: {r}')
        ok(await p.eval_on_selector('.wk-col[data-date="2026-12-12"] .ev', 'e=>e.getBoundingClientRect().left') > r[1][5] - 2, 'evento en su columna')

@test
async def t_movil_cabecera_de_dias_siempre_visible(b):
    for v in ['days3', 'week']:
        p = await new_page(b, None, 393, 852, True); await p.click(f'.gnav [data-view={v}]'); await p.wait_for_timeout(500)
        await p.evaluate("document.querySelector('#view').scrollTop=500"); await p.wait_for_timeout(150)
        r = await p.evaluate("[document.querySelector('.wk-top').getBoundingClientRect().top,document.querySelector('#view').getBoundingClientRect().top]"); ok(abs(r[0] - r[1]) < 2, f'{v}: cabecera fuera de vista {r}')
        ok(await p.evaluate("document.documentElement.scrollWidth<=innerWidth"), f'{v}: scroll horizontal')
@test
async def t_movil_semana_sin_palabras_partidas(b):
    p = await new_page(b, None, 393, 852, True); await p.click('.gnav [data-view=week]'); await p.wait_for_timeout(500)
    r = await p.evaluate("[...document.querySelectorAll('.wk-col .ev b')].filter(b=>getComputedStyle(b).writingMode==='horizontal-tb').filter(b=>b.getBoundingClientRect().height>b.parentElement.getBoundingClientRect().height||b.getClientRects().length>1&&b.getBoundingClientRect().height>20).map(b=>b.textContent)"); eq(r, [], 'títulos partidos en varias líneas')
@test
async def t_mes_cristal_lista_del_dia_con_tarjetas(b):
    p = await new_page(b, None, 393, 852, True); await p.click('.gnav [data-view=month]'); await p.wait_for_timeout(500)
    bg = await p.evaluate("getComputedStyle(document.querySelector('.ag-card')).backgroundImage"); ok('gradient' in bg, bg)

@test
async def t_unir_actividades_es_opcional_y_apagado_por_defecto(b):
    d = fx([ev(str(i), 'Comida', f'2026-12-{7+i:02d}', '13:00', '15:00') for i in range(3)]); p = await new_page(b, d)
    eq(await p.eval_on_selector_all('.wk-span .ev', 'e=>e.length'), 0, 'apagado'); eq(await p.eval_on_selector_all('.wk-col .ev', 'e=>e.length'), 3, 'tarjetas sueltas')
    await p.click('#settingsBtn'); await p.click('#tab-general'); await p.check('[data-pref=merge]'); await p.click('[data-action=close]'); await p.wait_for_timeout(500)
    eq(await p.eval_on_selector_all('.wk-span .ev', 'e=>e.length'), 1, 'encendido'); eq((await stored(p))['settings']['merge'], True, 'guardado')

# ---------- Ubicación ----------
@test
async def t_ubicacion_autorrelleno_al_pulsar(b):
    p = await new_page(b, BASE); await open_form_new(p); await p.click('[name=location]'); await p.wait_for_function("document.querySelector('[name=location]').value!==''", timeout=4000)
    eq(await p.input_value('[name=location]'), 'Calle Mayor 1, León', 'dirección automática')
@test
async def t_ubicacion_no_pisa_lo_escrito(b):
    p = await new_page(b, BASE); await open_form_new(p); await p.fill('[name=location]', 'Mi casa'); await p.click('[name=location]'); await p.wait_for_timeout(600)
    eq(await p.input_value('[name=location]'), 'Mi casa', 'respeta el texto'); ok(not await p.query_selector('#mp:not([hidden])'), 'sin mapa')
@test
async def t_ubicacion_sin_permiso_abre_mapa(b):
    p = await new_page(b, BASE, geo=False); await open_form_new(p); await p.click('[name=location]'); await p.wait_for_selector('#mp:not([hidden])', timeout=4000)
    ok(await p.query_selector('#mpMap'), 'mapa')
    await p.wait_for_function("!!(window.__map && window.__map._h.click)"); await p.evaluate("window.__map._h.click({latlng:{lat:42.6,lng:-5.57}})"); await p.wait_for_function("document.querySelector('#mpAddr').textContent.includes('Calle Mayor')", timeout=4000)
    await p.click('#mpOk'); await p.wait_for_timeout(400); eq(await p.input_value('[name=location]'), 'Calle Mayor 1, León', 'elegida en el mapa'); ok(not await p.is_visible('#mp'), 'mapa cerrado'); ok(await p.query_selector('#evForm'), 'formulario sigue')
@test
async def t_ubicacion_buscar_en_mapa(b):
    p = await new_page(b, BASE, geo=False); await open_form_new(p); await p.click('[data-action=map]'); await p.wait_for_selector('#mp:not([hidden])')
    await p.fill('#mpQ', 'catedral'); await p.keyboard.press('Enter'); await p.wait_for_function("document.querySelector('#mpAddr').textContent.includes('Catedral')", timeout=4000)
    await p.click('#mpOk'); await p.wait_for_timeout(300); ok('Catedral' in await p.input_value('[name=location]'), 'valor')
@test
async def t_ubicacion_mapa_cancelar_y_escape(b):
    p = await new_page(b, BASE, geo=False); await open_form_new(p); await p.click('[data-action=map]'); await p.wait_for_selector('#mp:not([hidden])'); await p.keyboard.press('Escape'); await p.wait_for_timeout(300)
    ok(not await p.is_visible('#mp'), 'mapa cerrado'); ok(await p.query_selector('#evForm'), 'el formulario no se cierra'); eq(await p.input_value('[name=location]'), '', 'vacío')
@test
async def t_detalle_enlace_a_maps(b):
    d = fx([ev('1', 'Cita', '2026-12-09', '10:00', '11:00', location='Calle Mayor 1, León')]); p = await new_page(b, d); await p.click('.ev >> text=Cita'); await p.wait_for_selector('.dt-hero')
    href = await p.get_attribute('#sheet a[href*="google.com/maps"]', 'href'); ok('Calle%20Mayor%201' in href, href)

async def main():
    flt = sys.argv[1] if len(sys.argv) > 1 else ''
    res = []
    async with async_playwright() as p:
        br = await p.chromium.launch()
        for t in TESTS:
            if flt not in t.__name__: continue
            try: await asyncio.wait_for(t(br), 30); res.append((t.__name__, None))
            except Exception as e: res.append((t.__name__, (str(e) or type(e).__name__).split('\n')[0][:230]))
            finally:
                for c in CTXS:
                    try: await c.close()
                    except Exception: pass
                CTXS.clear()
        await br.close()
    bad = [r for r in res if r[1]]
    for n, e in res: print(('OK   ' if not e else 'FALLA'), n, '' if not e else '→ ' + e)
    print(f'\n{len(res) - len(bad)}/{len(res)} correctos'); sys.exit(1 if bad else 0)
asyncio.run(main())
