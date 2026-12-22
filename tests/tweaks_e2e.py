"""Reading settings added for 'more tweaks': page look, audio, header & navigation, display.

  python3 tests/tweaks_e2e.py
"""
import os, threading, http.server, functools
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8098; URL = f'http://127.0.0.1:{PORT}/index.html'
fails = []
def check(c, m): print(('  ✓ ' if c else '  ✗ ') + m); c or fails.append(m)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Q, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()

SET = """(([k,v])=>{const d=document.querySelector('#drawer');const el=d.querySelector('[data-k="'+k+'"]');
  if(el.type==='checkbox'){el.checked=v;el.dispatchEvent(new Event('change',{bubbles:true}));}
  else{el.value=String(v);el.dispatchEvent(new Event(el.tagName==='SELECT'?'change':'input',{bubbles:true}));if(el.tagName==='SELECT')el.dispatchEvent(new Event('change',{bubbles:true}));}
  return true;})"""

with sync_playwright() as p:
    b = p.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
    c = b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, service_workers='block')
    c.add_init_script("localStorage.setItem('nur.settings', JSON.stringify({lang:'ar',locMode:'manual',loc:{name:'Dibis',lat:35.65,lng:44.06,tz:'Asia/Baghdad'}}))")
    pg = c.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(URL + '#home'); pg.wait_for_timeout(1200)
    pg.evaluate("openSurah(67)"); pg.wait_for_timeout(1800)
    check(pg.is_visible('#qHead'), 'header shown on entry')
    def set_(k, v):
        pg.evaluate(SET, [k, v]); pg.wait_for_timeout(150)
    pg.evaluate("openDrawer()"); pg.wait_for_timeout(300)

    set_('cartouche', 'page')
    check('صفحة' in pg.evaluate("document.querySelector('#qhGo small').textContent"), 'header shows the page number')
    set_('cartouche', 'juz')
    check('الجزء' in pg.evaluate("document.querySelector('#qhGo small').textContent"), 'header switches back to juz')

    pg.evaluate("openDrawer()"); pg.wait_for_timeout(200)
    set_('showHead', False)
    check(pg.evaluate("document.querySelector('#qHead').hidden") and pg.evaluate("getComputedStyle(document.querySelector('.qbar')).display") != 'none', 'hiding the header brings back the old toolbar')
    pg.evaluate("openDrawer()"); pg.wait_for_timeout(200)
    set_('showHead', True)
    check(not pg.evaluate("document.querySelector('#qHead').hidden"), 'showing the header again')

    pg.evaluate("openDrawer()"); pg.wait_for_timeout(200)
    set_('gotoTab', 'juz'); set_('gotoTab', 'go')
    set_('lineH', 2.8)
    check(pg.evaluate("getComputedStyle(document.querySelector('.mushaf')).getPropertyValue('--qlh')").strip() == '2.8', 'line spacing sets the page variable')
    check(pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.mtext')).lineHeight) > 40"), 'line spacing applies to the text')
    set_('lineH', 2.3)
    set_('pageW', 600)
    check(pg.evaluate("document.documentElement.style.getPropertyValue('--pagew')") == '600px', 'page width setting')
    set_('pageW', 0)
    set_('bismShow', False)
    check(pg.evaluate("document.body.classList.contains('no-bism')"), 'basmala can be hidden')
    set_('bismShow', True)
    set_('ayahNum', 'plain')
    check(pg.evaluate("document.body.classList.contains('plain-num')"), 'plain ayah numbers')
    set_('ayahNum', 'ornate')

    pg.evaluate("openDrawer()"); pg.wait_for_timeout(200)
    set_('rate', 1.25)
    check(pg.evaluate("A.el.playbackRate") == 1.25, 'playback speed applies to the audio')
    set_('gap', 3)
    check(pg.evaluate("S.gap") == 3, 'pause between ayahs is saved')
    set_('sleep', 15)
    check(pg.evaluate("A.sleepM") == 15, 'sleep timer is set')
    set_('sleep', 0)

    pg.evaluate("openDrawer()"); pg.wait_for_timeout(200)
    set_('dim', 40)
    check(pg.evaluate("document.documentElement.style.getPropertyValue('--dim')") == '0.4', 'dim setting')
    check(pg.evaluate("!!document.querySelector('#dimOv')"), 'dim overlay exists')
    set_('reduce', True)
    check(pg.evaluate("document.documentElement.classList.contains('rm')"), 'reduce motion class')
    set_('bigtap', True)
    check(pg.evaluate("document.documentElement.classList.contains('bigtap')"), 'larger tap targets class')
    set_('reduce', False); set_('bigtap', False)

    check(pg.evaluate("document.documentElement.scrollWidth") <= 390, 'no sideways scrolling')
    check(not errs, 'no page errors ' + ' | '.join(errs))
    c.close()

    # Do not overwrite preferences on reload. These checks also exercise the
    # live controls without changing the prayer calculation or GPS consent.
    c = b.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True, service_workers='block')
    c.add_init_script("""if (!localStorage.getItem('nur.settings'))
        localStorage.setItem('nur.settings',JSON.stringify({lang:'en',locMode:'off',
        loc:{name:'Dibis',lat:35.65,lng:44.06,tz:'Asia/Baghdad',fid:900002},adj:{fajr:2}}))""")
    pg = c.new_page()
    errs = []
    pg.on('pageerror',lambda e: errs.append(str(e)))
    pg.set_default_timeout(8000)
    pg.goto(URL+'#prayer')
    pg.wait_for_selector('#nextName')
    def toggle(pref):
        pg.locator('label:has([data-pref="'+pref+'"])').click()
    check(pg.locator('.ptimes .pt').count()==6 and pg.is_hidden('#localClock'), 'cards and optional clock default')
    pg.click('#prayerOptions summary')
    pg.click('[data-choice=layout][data-value=list]')
    pg.click('[data-choice=size][data-value="34"]')
    for pref in ['clock','seconds','coords','h24']:
        toggle(pref)
    check(pg.is_visible('#cityTime') and pg.is_hidden('.loc-coords'), 'clock and coordinate controls')
    check(pg.inner_text('#nextDelta').count(':')==1 and pg.evaluate('S.h24'), 'minute countdown and 24-hour clock')
    check(pg.evaluate("getComputedStyle(document.querySelector('.pt .t')).fontSize==='34px'"),'prayer text resized')
    pg.reload()
    pg.wait_for_selector('#cityTime')
    check(pg.evaluate("prayerPrefs().layout==='list' && S.h24 && !prayerPrefs().coords && !prayerPrefs().seconds"),'prayer display persists after reload')
    pg.click('#prayerOptions summary')
    pg.set_viewport_size({'width':320,'height':650})
    for lang in ['en','ar','ku','kb','kl','es','fr','de']:
        pg.evaluate("async lang=>{ S.lang=lang; I18N_MEMO.clear(); applyLang(false); await RENDER.prayer(); }",lang)
        check(pg.evaluate("document.documentElement.scrollWidth<=innerWidth && document.querySelector('#prayerOptions').open"),lang+' prayer options fit narrow screen')
    pg.set_viewport_size({'width':390,'height':844})
    pg.click('[data-display=reset]')
    check(pg.evaluate("S.adj.fajr===2 && S.loc.fid===900002 && S.locMode==='off' && !S.h24 && prayerPrefs().layout==='cards'"),'display reset preserves location and adjustments')
    pg.click('[data-display=done]')
    pg.evaluate("""async () => {
      S.lang='en'; I18N_MEMO.clear(); applyLang(false); S.locMode='always';
      navigator.geolocation.getCurrentPosition=ok=>ok({coords:{latitude:36.19,longitude:44.01}});
      await RENDER.prayer();
    }""")
    pg.click('#v-prayer [data-loc=refresh]')
    pg.wait_for_function("S.loc.fid===77359")
    check('Location checked' in pg.inner_text('#v-prayer [data-geo-status]') and pg.evaluate("S.locMode==='always'"),'one-tap refresh checks Erbil and preserves consent')
    # Build the entire list, including all Syrian rows, even with GPS selected.
    pg.click('#v-prayer [data-loc=open]')
    pg.wait_for_selector('#cityResults .lsitem.on')
    query = pg.locator('#locSheet input')
    check(pg.locator('#cityResults .lsitem').count() == pg.evaluate('locEntries().length'), 'city list opens')
    for alias, city in [('هەولێر','Erbil'), ('أربيل','Erbil'), ('Hawler','Erbil'),
                        ('دهۆک','Duhok'), ('Slemani','Sulaymaniyah'), ('دمشق','Damascus')]:
        query.fill(alias)
        check(city in pg.locator('#cityResults .lsitem').first.inner_text(),alias + ' matches ' + city)
    query.fill('zzzzzxy')
    check(pg.is_visible('#cityResults .lsnone'), 'unknown city offers a retry')
    pg.click('#cityResults [data-ls=clear]')
    pg.click('#locSheet .lsback')
    check(pg.evaluate("S.loc.fid===77359 && S.locMode==='always'"), 'cancel keeps automatic location')
    # A different source must survive reload and supply the same times to
    # the app, the full-year export and local / push reminder schedules.
    check(pg.input_value('#ptSource')=='default','new timetable is opt-in')
    pg.select_option('#ptSource','kdev')
    check(pg.evaluate("""kdActive() && S.locMode==='always' && S.adj.fajr===2 &&
        Object.keys(OPT.data.kdev.sheets).length===214 &&
        dayTimes(2026,12,19).fajr.toISOString()==='2026-12-19T02:58:00.000Z'"""),
        'import covers all sheets and respects existing offsets')
    pg.evaluate("applyLoc('f:77398'); S.adj.fajr=0; save(); RENDER.prayer()")
    pg.reload()
    pg.wait_for_selector('[data-pm=year]')
    check(pg.evaluate("""kdActive() && S.loc.fid===77398 &&
        dayTimes(2026,1,1).maghrib.toISOString()==='2026-01-01T14:00:00.000Z' &&
        +remOccur({anchor:'maghrib'},2026,1,1)===+dayTimes(2026,1,1).maghrib"""),
        'persisted Kalar timetable drives reminders')
    pg.evaluate("pMonth=[2028,4]; RENDER.prayer()")
    check(pg.locator('table.month sup').count()==1,'estimated sunrise marked in monthly view')
    with pg.expect_download() as item:
        pg.click('[data-pm=year]')
    import csv
    with item.value.path().open(encoding='utf-8-sig') as file:
        csv_rows=list(csv.DictReader(file))
    check(len(csv_rows)==366 and csv_rows[59]['Date']=='2028-02-29' and
          csv_rows[0]['Maghrib']=='17:00' and csv_rows[111]['Estimated fields']=='Sunrise',
          'full-year CSV includes leap day and estimated fields')
    pg.select_option('#ptSource','default')
    check(pg.evaluate("dayTimes(2026,1,1).maghrib.toISOString()==='2026-01-01T14:02:00.000Z'"),
          'switching back restores the original Kalar table')
    pg.evaluate("applyLoc('f:121364'); RENDER.prayer()")
    check(pg.evaluate("""kdActive() && locTZ()==='Asia/Damascus' &&
      dayTimes(2026,1,1).sunrise.toISOString()==='2026-01-01T04:43:00.000Z'"""),
      'Syrian sheet uses standard-time offset')
    pg.evaluate("applyLoc('f:900002'); RENDER.prayer()")
    check(pg.is_visible('.kd-picker small') and pg.evaluate('!kdActive() && officialOn()'),
          'unsupported towns show an explicit fallback')
    pg.evaluate("applyLoc('f:77359'); S.ptOfficial=false; save(); RENDER.prayer()")
    pg.select_option('#ptSource','default')
    check(pg.evaluate('!officialOn()'), 'custom calculation preference is preserved')

    pg.click('#v-prayer [data-loc=open]')
    pg.fill('#locSheet input','Dohuk')
    pg.click('#cityResults .lsitem')
    pg.wait_for_selector('#v-prayer .loc-title:has-text("Duhok")')
    check(pg.evaluate("S.loc.fid===77340 && S.locMode==='off' && officialOn()") and pg.locator('.ptimes .pt').count()==6,
          'selecting a city switches to its timetable')
    pg.evaluate("openSurah(67)")
    pg.wait_for_selector('#m-67-1')
    pg.click('#qhSet')
    pg.locator('#read-speed').fill('26')
    pg.click('[data-choice=preset][data-value=large]')
    check(pg.evaluate("S.readerLayouts.portrait.qsize===44 && S.readerLayouts.portrait.speed===26"),'reader preset preserves scroll speed')
    toggle('showScroll')
    toggle('stopSurah')
    pg.click('[data-reader=done]')
    check(pg.is_hidden('#asFab') and pg.evaluate('S.hideScrollButton && S.stopSurah'),'distraction-free scrolling controls')
    pg.evaluate("async () => { AS.on=true; await asEnd(); }")
    check(pg.evaluate('!AS.on && R.range.s===67'),'end of surah pauses automatic scrolling')
    check(not errs, 'display controls have no page errors ' + ' | '.join(errs))
    c.close()
    b.close()
print('\nALL PASSED' if not fails else f'\n{len(fails)} FAILED'); raise SystemExit(1 if fails else 0)
