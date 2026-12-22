"""Reader header (play · surah cartouche · settings) and the "Go to" panel, on a 390 px phone in Arabic.

  python3 tests/reader_header_e2e.py
"""
import os, threading, http.server, functools
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8097; URL = f'http://127.0.0.1:{PORT}/index.html'
fails = []
def check(c, m): print(('  ✓ ' if c else '  ✗ ') + m); c or fails.append(m)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Q, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()

with sync_playwright() as p:
    b = p.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
    c = b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, service_workers='block')
    c.add_init_script("localStorage.setItem('nur.settings', JSON.stringify({lang:'ar',locMode:'manual',loc:{name:'Dibis',lat:35.65,lng:44.06,tz:'Asia/Baghdad'}}))")
    pg = c.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(URL + '#home'); pg.wait_for_timeout(1200)
    check(pg.evaluate("document.querySelector('#qHead').hidden"), 'header hidden outside the reader')
    pg.evaluate("openSurah(67)"); pg.wait_for_timeout(2000)
    # Quick search is optional. The title and both sets of controls stay visible.
    def reading_settings():
        if pg.is_visible('#qhSet'):
            pg.click('#qhSet')
        else:
            pg.locator('#qBody').evaluate("el => el.click()")  # Tap the margin in focus mode.
        pg.wait_for_selector('#readPanel')
    def change(field, value):
        pg.locator('#read-' + field).fill(str(value))
    def turn(width, height):
        pg.set_viewport_size({'width': width, 'height': height})
        pg.wait_for_timeout(350)
    check(all(pg.is_visible(x) for x in ['#qHead','#qhPlay','#qhSet','#bottom','#qBody .shead']),
          'reader opens with the complete header and bottom tabs')
    check(all(pg.is_hidden(x) for x in ['.side','.topbar','.qbar','#player','#readFind','#rfQuery']),
          'search row, duplicate bars and inactive player hidden on entry')
    check(pg.evaluate("""document.querySelector('#readerHead').offsetHeight ===
          document.querySelector('#qHead').offsetHeight"""), 'no reserved space for hidden search')
    # Model the status row even in Chromium, which normally reports a zero inset.
    for w,h,inset,header in [(440,956,62,100),(393,852,59,100),(390,844,47,95),
                              (320,568,0,48),(844,390,0,48),(820,1180,24,80)]:
        turn(w,h)
        check(pg.evaluate("""([inset,header]) => {
          document.body.style.setProperty('--qh-inset',inset+'px');
          const rect = s => document.querySelector(s).getBoundingClientRect();
          const head=rect('#readerHead'), name=rect('#qhGo b'), juz=rect('#qhGo small');
          const separate = juz.bottom<=name.top || name.right<=juz.left || juz.right<=name.left;
          return head.height===header && head.top===0 && name.bottom<=head.bottom &&
            separate && Math.round(juz.top)>=inset-4 &&
            ['#qhPlay','#qhSet'].every(s=>{
              const button=rect(s), icon=rect(s+' svg');
              return icon.top>=inset && button.bottom<=head.bottom &&
                (innerWidth>innerHeight || (button.width>=44 && button.height>=44));
            });
        }""", [inset, header]), f'{w} × {h} with {inset}px top inset keeps title and controls in compact header')
    pg.evaluate("document.body.style.removeProperty('--qh-inset')")
    # Exercise the production padding rule with the 34 px bottom inset of a tall iPhone.
    pg.evaluate("""() => {
        for (const tag of document.querySelectorAll('style')) {
            if (tag.textContent.includes('body.q-reading #bottom{display:flex'))
                tag.textContent=tag.textContent.replaceAll(/env\\(safe-area-inset-bottom[^)]*\\)/g,'34px');
        }
    }""")
    for w,h in [(440,956),(844,390),(390,844)]:
        turn(w,h)
        check(pg.evaluate("""() => {
          const nav=document.querySelector('#bottom'), tabs=nav.querySelectorAll('a');
          const inset=parseFloat(getComputedStyle(nav).paddingBottom);
          return inset===12 && nav.getBoundingClientRect().bottom===innerHeight &&
            tabs.length===7 && tabs[3].dataset.v==='qibla' && tabs[6].dataset.v==='settings' && !nav.querySelector('#bottomEdit') &&
            Array.from(tabs).every(el=>el.getBoundingClientRect().bottom<=innerHeight-12) &&
            document.querySelector('#asFab').getBoundingClientRect().bottom<=nav.getBoundingClientRect().top;
        }"""), f'{w} × {h} has compact bottom spacing and accessible tabs')
        check(pg.evaluate("""() => {
          const title=document.querySelector('#qhGo'), bounds=title.getBoundingClientRect();
          return Array.from(title.children).every(el=>{
            const r=el.getBoundingClientRect();
            return r.top>=bounds.top && r.bottom<=bounds.bottom;
          });
        }"""), f'{w} × {h} keeps the Arabic title inside the header')
    check(pg.evaluate("""getComputedStyle(document.querySelector('#qHead')).paddingTop==='0px' &&
          document.querySelector('#qHead').offsetHeight<=56"""), 'compact header without an extra status strip')
    pg.click('#qhSet')
    def appearance(mode):
        pg.click('[data-choice="appearance"][data-value="'+mode+'"]')
        pg.wait_for_selector('[data-choice="appearance"][data-value="'+mode+'"][aria-pressed="true"]')
    def paper():
        return pg.evaluate("getComputedStyle(document.querySelector('#qBody .mushaf')).backgroundColor")
    appearance('dark')
    night = paper()
    pg.evaluate("S.rbTheme='c-burgundy';applyAppColours()")
    check(pg.evaluate("document.documentElement.dataset.theme==='dark'") and night != paper(),
          'dark Quran paper follows the app accent')
    pg.emulate_media(color_scheme='light')
    appearance('auto')
    pg.wait_for_function("document.documentElement.dataset.theme==='light'")
    day = paper()
    pg.emulate_media(color_scheme='dark')
    pg.wait_for_function("document.documentElement.dataset.theme==='dark'")
    check(day != paper() and pg.evaluate("LS.get('settings',{}).themeAuto"), 'Auto follows phone appearance and stays selected')
    appearance('light')
    check(day == paper() and pg.evaluate("!S.themeAuto"), 'manual light overrides a dark phone setting')
    pg.evaluate("S.rbTheme='green';applyAppColours()")
    pg.locator('label:has([data-pref="showFind"])').click()
    pg.click('[data-reader=done]')
    check(pg.is_visible('#rfQuery'), 'reader search can still be enabled deliberately')
    check(pg.evaluate("""document.querySelector('#rfQuery').getBoundingClientRect().top >=
          document.querySelector('#qHead').getBoundingClientRect().bottom"""), 'search under heading')
    pg.fill('#rfQuery','البقرة')
    check('البقرة' in pg.inner_text('#rfMenu'), 'Arabic Surah name')
    pg.fill('#rfQuery','٢:٢٥٥')
    pg.click('#rfMenu [role=option]')
    pg.wait_for_selector('#m-2-255.cur')
    check(pg.evaluate("""document.querySelector('#m-2-255').getBoundingClientRect().top >=
          document.querySelector('#rfQuery').getBoundingClientRect().bottom"""), 'start of long ayah visible')
    # A nearby ayah may intersect the reading line. The chosen one wins
    # even after the temporary highlight has gone away.
    pg.wait_for_selector('#m-2-255.cur', state='hidden', timeout=5000)
    pg.evaluate("window.__originalPlay=playAt; window.__chosen=[]; playAt=i=>__chosen.push(R.items[i].n); 0")
    pg.click('#qhPlay')
    check(pg.evaluate("__chosen") == [255], 'Play starts at the search result')
    pg.evaluate("window.scrollTo(0,0)")
    pg.wait_for_function("scrollY < 3")
    pg.click('#qhPlay')
    check(pg.evaluate("__chosen") == [255, 1], 'scrolling away releases the search result')
    pg.evaluate("playAt=__originalPlay; 0")
    pg.fill('#rfQuery','Al-Mulk')
    pg.press('#rfQuery','Enter')
    pg.wait_for_selector('#m-67-1')
    pg.wait_for_function("scrollY < 3")
    check('الملك' in pg.inner_text('#qhGo'), 'Latin search returns to Surat al-Mulk')
    pg.click('#qhSet')
    pg.wait_for_selector('#readPanel')
    for pref, target in [('showFind','#rfQuery'),('showNav','#bottom')]:
        label = pg.locator('label:has([data-pref="'+pref+'"])')
        label.click()
        check(pg.is_hidden(target), pref + ' can be disabled')
        label.click()
        check(pg.is_visible(target), pref + ' can be restored')
    pg.click('[data-reader=done]')
    check(pg.is_visible('#asFab') and not pg.is_visible('#asBar'), 'one compact auto-scroll button')
    pg.click('#asFab')
    pg.wait_for_function('AS.on && scrollY > 1', timeout=5000)
    pg.click('#asFab')
    check(pg.evaluate('!AS.on') and not pg.is_visible('#asBar'), 'start / pause stays compact')
    pg.evaluate('window.scrollTo(0,0)')
    reading_settings()
    for field, value in [('qsize',40), ('lineH',2.25), ('edge',22), ('speed',30)]:
        change(field, value)
    check(pg.evaluate("""getComputedStyle(document.querySelector('.mtext')).lineHeight === '90px' &&
        getComputedStyle(document.querySelector('#qBody')).paddingLeft === '22px'"""), 'portrait settings apply')
    pg.click('[data-reader=done]')
    pg.evaluate("document.querySelector('#m-67-14').scrollIntoView({block:'center'})")
    pg.wait_for_timeout(400)
    turn(844,390)
    check(pg.evaluate("""(() => {const r=document.querySelector('#m-67-14').getBoundingClientRect();
        return r.top < innerHeight && r.bottom > 0})()"""), 'rotation retains reading position')
    check(pg.evaluate("document.documentElement.scrollWidth") <= 844, 'landscape has no horizontal overflow')
    reading_settings()
    check(pg.input_value('#read-speed') == '18', 'landscape has separate preferences')
    change('speed', 42)
    turn(390,844)
    check(pg.input_value('#read-speed') == '30' and pg.input_value('#read-qsize') == '40', 'portrait settings restored')
    pg.click('[data-reader=reset]')
    check(pg.input_value('#read-speed') == '18', 'reset current orientation')
    turn(844,390)
    check(pg.input_value('#read-speed') == '42', 'reset leaves the other orientation unchanged')
    turn(390,844)
    pg.click('[data-reader=menus]')
    check(all(pg.is_hidden(x) for x in ['#qHead','#bottom','#rfQuery']), 'focus mode is optional')
    reading_settings()
    pg.click('[data-reader=menus]')
    pg.evaluate('window.scrollTo(0,0)')
    pg.wait_for_timeout(450)
    check(pg.is_visible('#bottom') and pg.is_visible('#qHead'), 'menus can be restored on demand')
    t = pg.evaluate("document.querySelector('#qHead').innerText")
    check('سورة الملك' in t and 'التاسع والعشرون' in t, 'cartouche shows juz 29 · Surat al-Mulk')
    pos = pg.evaluate("[document.querySelector('#qhPlay').getBoundingClientRect().left, document.querySelector('#qhSet').getBoundingClientRect().left]")
    check(pos[0] < 100 and pos[1] > 290, 'play button top-left, settings top-right')
    check(pg.evaluate("getComputedStyle(document.querySelector('.topbar')).display") == 'none', 'phone top bar replaced by the header')
    pg.click('#qhGo'); pg.wait_for_timeout(500)
    check(pg.evaluate("document.querySelector('#qGo').classList.contains('on')"), 'tapping the cartouche opens Go to')
    def spin(k, i):
        pg.evaluate(f"(()=>{{const w=document.querySelector('#qGo [data-w=\"{k}\"]'); w.scrollTop={i}*40; w.dispatchEvent(new Event('scroll'));}})()"); pg.wait_for_timeout(450)
        return pg.evaluate("[QG.s,QG.n,JUZ[gIndex(QG.s,QG.n)],PAGE[gIndex(QG.s,QG.n)]]")
    check(spin('p', 581) == [78, 1, 30, 582], 'page wheel 582 → An-Naba 1, juz 30')
    check(spin('j', 1) == [2, 142, 2, 22], 'juz wheel 2 → Al-Baqarah 142, page 22')
    check(spin('s', 113) == [114, 1, 30, 604], 'surah wheel 114 → page 604')
    pg.fill('#qgoQ', 'القلم'); pg.wait_for_timeout(300)
    check(pg.evaluate("QG.s") == 68, 'typing a surah name moves the wheels')
    pg.click('[data-qg=goto]'); pg.wait_for_timeout(1800)
    check(pg.evaluate("R.range.s") == 68 and 'سورة القلم' in pg.evaluate("document.querySelector('#qHead').innerText"), '«انتقل» opens the chosen surah')
    pg.click('#qhGo'); pg.wait_for_timeout(300); pg.click('[data-tab=juz]'); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelectorAll('#qGo .qgo-row').length") == 30, 'juz tab lists 30 parts')
    pg.click('[data-tab=sura]'); pg.wait_for_timeout(200)
    check(pg.evaluate("document.querySelectorAll('#qGo .qgo-row').length") == 114, 'surah tab lists 114 surahs')
    pg.go_back(); pg.wait_for_timeout(300)
    check(not pg.evaluate("document.querySelector('#qGo').classList.contains('on')") and pg.evaluate("curView") == 'quran', 'phone back button closes the panel only')
    pg.evaluate("openSurah(67)"); pg.wait_for_timeout(1500)
    pg.click('.ma[data-i="4"] .amark'); pg.wait_for_timeout(500)
    check(pg.evaluate("document.querySelector('#sheet').classList.contains('on')") and not pg.evaluate("document.querySelector('#sheet [data-sh=play]')"), 'ayah sheet has no separate play button')
    pg.evaluate("window.__pl=[]; playAt=i=>{__pl.push(i)}; 0")  # trailing 0: evaluate would call a returned function
    pg.click('#qhPlay'); pg.wait_for_timeout(200)
    check(pg.evaluate("__pl") == [4] and not pg.evaluate("document.querySelector('#sheet').classList.contains('on')"), 'top-left play starts from the tapped ayah')
    # Use a text fragment so the tap never lands on the verse number.
    verse = pg.locator('#m-67-5')
    verse.evaluate("el => el.scrollIntoView({block:'center'})")
    pg.wait_for_timeout(350)
    point = verse.evaluate("""el => {
        const r = document.createRange();
        r.selectNodeContents(el.firstChild);
        const line = r.getClientRects()[0];
        return [line.left + line.width / 2, line.top + line.height / 2];
    }""")
    pg.touchscreen.tap(*point)
    pg.wait_for_selector('#ayahActions')
    check(pg.eval_on_selector_all('#ayahActions button', 'els => els.map(el=>el.dataset.ayahAction)') ==
          ['play','bookmark','remove'] and pg.is_visible('#m-67-5.sel') and pg.is_hidden('#readPanel'),
          'tapping ayah text highlights it and shows only Play, Add bookmark and Remove bookmark')
    check(pg.evaluate("""() => {
        const rect = id => document.querySelector(id).getBoundingClientRect();
        const box = rect('#ayahActions'), verse = rect('#m-67-5');
        return box.left >= 0 && box.right <= innerWidth && box.top >= rect('#readerHead').bottom &&
          box.bottom <= rect('#asFab').top && (box.bottom <= verse.top || box.top >= verse.bottom);
    }"""), 'ayah controls fit between the header and auto-scroll and leave the verse clear')
    add, remove = '[data-ayah-action=bookmark]', '[data-ayah-action=remove]'
    count = "LS.get('bookmarks', []).filter(b => b.s === 67 && b.n === 5).length"
    check(pg.is_enabled(add) and pg.is_disabled(remove), 'only Add is enabled for an unsaved verse')
    pg.tap(add)
    check(pg.evaluate(count) == 1 and pg.is_disabled(add) and pg.is_enabled(remove), 'first star adds one bookmark')
    pg.touchscreen.tap(*point)
    check(pg.is_hidden('#ayahActions') and pg.is_hidden('.ma.sel'), 'tapping the same ayah dismisses its controls')
    pg.touchscreen.tap(*point)
    pg.tap(remove)
    check(pg.evaluate(count) == 0 and pg.is_enabled(add) and pg.is_disabled(remove), 'second star removes the saved bookmark')
    pg.tap('[data-ayah-action=play]')
    check(pg.evaluate("__pl") == [4,4] and pg.is_hidden('#ayahActions'), 'inline Play starts at the chosen ayah')
    check(pg.evaluate("document.documentElement.scrollWidth") <= 390, 'no sideways scrolling')
    check(not errs, 'no page errors ' + ' | '.join(errs))
    b.close()
print('\nALL PASSED' if not fails else f'\n{len(fails)} FAILED'); raise SystemExit(1 if fails else 0)
