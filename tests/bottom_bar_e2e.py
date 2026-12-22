"""Settings provides the tab editor and board controls. Settings stays accessible.

  python3 tests/bottom_bar_e2e.py
"""
import os, threading, http.server, functools
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8100; URL = f'http://127.0.0.1:{PORT}/index.html'
fails = []
def check(c, m): print(('  ✓ ' if c else '  ✗ ') + m); c or fails.append(m)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Q, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
TABS = "() => [...document.querySelectorAll('#bottom a')].map(a => a.dataset.v)"

with sync_playwright() as p:
    b = p.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
    c = b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, service_workers='block')
    c.add_init_script("localStorage.setItem('nur.settings', JSON.stringify({lang:'en',locMode:'manual',loc:{name:'Dibis',lat:35.65,lng:44.06,tz:'Asia/Baghdad'}}))")
    pg = c.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(URL + '#home'); pg.wait_for_timeout(1200)
    default_tabs = ['home','quran','prayer','qibla','azkar','tasbih','settings']
    check(pg.evaluate(TABS) == default_tabs, 'seven tabs include Qibla beside Prayer')

    check(pg.locator('#bottom button, [data-theme-btn], #v-home .rb-bar, #v-home #offBadge').count() == 0,
          'Home and navigation have no standalone edit, appearance or offline controls')
    check(pg.inner_text('#bottom [data-v=settings]') == 'Settings', 'Settings replaces More')
    for width, height, inset in [(440,956,62), (390,844,47), (320,568,0), (844,390,0)]:
        pg.set_viewport_size({'width': width, 'height': height})
        check(pg.evaluate('''inset => {
            const bar = document.querySelector('.topbar');
            bar.style.setProperty('--status-top',inset+'px');
            const logo = bar.querySelector('.logo').getBoundingClientRect();
            return bar.offsetHeight === inset + 34 && logo.top >= inset &&
              document.documentElement.scrollWidth <= innerWidth + 1;
        }''', inset), f'{width} × {height} has compact branding below the status area')
    pg.set_viewport_size({'width': 390,'height': 844})
    pg.evaluate("document.querySelector('.topbar').style.removeProperty('--status-top')")
    pg.click('#bottom a[data-v=settings]')
    check(all(pg.is_visible('#v-settings ' + k) for k in ['#rbPick','#rbLay','#bottomEdit','a[href="#more"]',
          'a[href="#device"]','.langsel','#appUpdates']), 'Settings contains all relocated controls')
    pg.evaluate("onOfflineMsg({type:'offline-status',build:BUILD_ID,cached:10,total:10})")
    check('Works offline' in pg.inner_text('#v-settings #offBadge'), 'offline status is reported in Settings')
    for mode in ['dark', 'sepia', 'auto', 'light']:
        pg.click(f'#settingModes [data-t="{mode}"]')
        check(pg.evaluate("chosenAppearance()") == mode and pg.locator('#settingModes [aria-pressed=true]').count() == 1,
              f'{mode} is selected and saved')
    pg.click('#rbPick')
    pg.click('[data-pick="c-turquoise"]')
    check(pg.inner_text('#boardThemeName') == 'Turquoise Tiles', 'window theme reflects the new selection')
    pg.click('#rbLay')
    check(pg.is_visible('#homePb') and pg.is_visible('#layBar'), 'Layout opens the Home board editor')
    pg.click('#layBar [data-l=cancel]')
    pg.click('#bottom a[data-v=settings]')
    pg.click('#appUpdates')
    check(pg.is_visible('#updBtn'), 'App updates opens the update check')
    pg.click('#modal [data-close]')
    pg.click('#v-settings a[href="#more"]')
    check(pg.is_visible('#moreGrid') and pg.is_visible('#moreGrid a[href="#qibla"]') and
          pg.is_visible('#bottom .on[data-v=settings]'), 'All tools and its Settings parent are reachable')
    pg.click('#bottom a[data-v=settings]')
    pg.click('#bottomEdit'); pg.wait_for_timeout(300)
    check(pg.evaluate("document.querySelector('#modal').classList.contains('on')"), 'Edit opens the editor')
    pg.click('.bed-row[data-k="prayer"] [data-tg]'); pg.wait_for_timeout(200)
    check(pg.evaluate(TABS) == ['home','quran','qibla','azkar','tasbih','settings'], 'turning Prayer off removes it from the bar')
    pg.click('.bed-row[data-k="search"] [data-tg]'); pg.wait_for_timeout(200)
    check(pg.evaluate(TABS) == ['home','quran','search','qibla','azkar','tasbih','settings'], 'turning Search on adds it')
    pg.click('.bed-row[data-k="search"] [data-mv="-1"]'); pg.wait_for_timeout(200)
    # Latin is hidden. Move Search past it and then past the visible Quran tab.
    pg.click('.bed-row[data-k="search"] [data-mv="-1"]'); pg.wait_for_timeout(200)
    check(pg.evaluate(TABS)[1:3] == ['search','quran'], 'moving Search up reorders the bar')
    pg.click('.bed-row[data-k="latin"] [data-tg]'); pg.wait_for_timeout(200)
    check(pg.evaluate(TABS) == ['home','search','quran','qibla','azkar','tasbih','settings'], 'bar never shows more than 7 tabs')
    check(pg.evaluate("document.querySelector('.bed-row[data-k=\"settings\"] [data-tg]').disabled"), 'Settings cannot be turned off')
    pg.click('.bed-row[data-k="qibla"] [data-tg]')
    pg.evaluate("renderBottom()")
    check('qibla' not in pg.evaluate(TABS), 'Qibla can still be hidden after upgrading')
    pg.click('#bedReset'); pg.wait_for_timeout(200)
    check(pg.evaluate(TABS) == default_tabs, 'Reset restores the default bar')
    pg.click('[data-close]'); pg.wait_for_timeout(200)
    pg.click('#bottom a[data-v=qibla]')
    check(pg.is_visible('#v-qibla') and pg.is_visible('#bottom .on[data-v=qibla]'),
          'Qibla opens directly from the tab bar')
    pg.click('#bottom a[data-v="azkar"]'); pg.wait_for_timeout(500)
    check(pg.evaluate("curView") == 'azkar', 'tabs still navigate')
    pg.click('#bottom a[data-v="tasbih"]')
    check(pg.evaluate("curView") == 'tasbih' and pg.evaluate("document.querySelectorAll('#bottom a.on').length") == 1,
          'Tasbih opens with only its own tab selected')
    check(pg.evaluate("document.documentElement.scrollWidth") <= 390, 'bar fits 390 px with Settings')
    pg.evaluate('''() => {
        const old = ['quran','more','prayer','home'];
        LS.set('bottomCfg', {order:old, on:old});
        renderBottom();
    }''')
    check(pg.evaluate(TABS) == ['quran','settings','prayer','qibla','home'], 'custom tab order survives upgrades')
    pg.click('#bottom a[data-v=settings]')
    pg.select_option('#v-settings .langsel', 'ar')
    pg.wait_for_selector('html[dir=rtl] #v-settings.on')
    check('الإعدادات' in pg.inner_text('#bottom a[data-v=settings]') and
          pg.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), 'Arabic settings fit')
    check(not errs, 'no page errors ' + ' | '.join(errs))
    b.close()
print('\nALL PASSED' if not fails else f'\n{len(fails)} FAILED'); raise SystemExit(1 if fails else 0)
