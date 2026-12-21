"""App permission behaviour on a simulated iPhone (Chromium + stubs), and the Qibla page's width.

  python3 tests/permissions_e2e.py

iPhone rules being simulated (WebKit):
- DeviceOrientationEvent.requestPermission() answers 'denied' when called outside a tap, and is forgotten when
  the page closes, so every new launch needs one tap.
- Geolocation permission of a web app can be forgotten; navigator.permissions.query then says 'prompt'.
"""
import json, os, sys, threading, http.server, functools
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8093; URL = f'http://127.0.0.1:{PORT}/index.html'
fails = []
def check(c, m): print(('  ✓ ' if c else '  ✗ ') + m); c or fails.append(m)

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Q, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()

def init(geo_state, loc_mode='live'):
    return """
(() => {
  localStorage.setItem('nur.settings', JSON.stringify({ lang: 'en', locMode: '%s', loc: { name: 'Dibis', lat: 35.65, lng: 44.06, tz: 'Asia/Baghdad' }, ptOfficial: false }));
  window.__calls = { motion: 0, motionNoTap: 0, geo: 0, watch: 0 };
  /* iPhone-like motion permission */
  window.DeviceOrientationEvent = window.DeviceOrientationEvent || function () {};
  DeviceOrientationEvent.requestPermission = () => { __calls.motion++; const tap = navigator.userActivation && navigator.userActivation.isActive; if (!tap) __calls.motionNoTap++; return Promise.resolve(tap ? 'granted' : 'denied'); };
  Object.defineProperty(navigator, 'platform', { get: () => 'iPhone' });
  /* geolocation with a permission state */
  window.__permission = '%s';
  window.__geoStatus = new EventTarget();
  Object.defineProperty(__geoStatus, 'state', {get: () => __permission});
  const delay = window.setTimeout.bind(window);
  window.setTimeout = (fn, ms, ...args) => {
    if (ms === 180000 && typeof fn === 'function') window.__recover = fn;
    return delay(fn, ms, ...args);
  };
  if (__permission === 'missing') Object.defineProperty(navigator, 'permissions', {value:undefined});
  else if (navigator.permissions) {
    const q = navigator.permissions.query.bind(navigator.permissions);
    navigator.permissions.query = d => {
      if (!d || d.name !== 'geolocation') return q(d);
      if (__permission === 'unsupported') return Promise.reject(new TypeError('unsupported'));
      return Promise.resolve(__geoStatus);
    };
  }
  window.__visible = state => {
    Object.defineProperty(document, 'visibilityState', {configurable:true, value:state});
    document.dispatchEvent(new Event('visibilitychange'));
  };
  window.__coords = { latitude: 35.65, longitude: 44.06 };
  navigator.geolocation.getCurrentPosition = (ok, err, options) => { __calls.geo++; __calls.age = options.maximumAge; const coords = __coords; setTimeout(() => ok({ coords }), 10); };
  navigator.geolocation.watchPosition = ok => { __calls.watch++; window.__fix = ok; return 1; };
  navigator.geolocation.clearWatch = () => { __calls.cleared = true; };
})();""" % (loc_mode, geo_state)

with sync_playwright() as p:
    b = p.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
    def page(geo='prompt', ua_ios=True, hash='home', mode='live'):
        c = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, service_workers='block',
                          user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1' if ua_ios else None)
        c.add_init_script(init(geo, mode)); pg = c.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(URL + '#' + hash); pg.wait_for_timeout(2500)
        return c, pg, errs

    print('Location')
    for state, mode in [('prompt','live'), ('prompt','always'), ('missing','live'), ('unsupported','always')]:
        c, pg, errs = page(state, hash='prayer', mode=mode)
        pg.evaluate("__visible('hidden'); __visible('visible'); window.dispatchEvent(new Event('pageshow'))")
        pg.wait_for_timeout(200)
        check(pg.evaluate("__calls.geo === 0 && __calls.watch === 0 && S.loc && S.locMode === " + json.dumps(mode)),
              f'{mode}, {state}: no prompt on launch or resume, city and mode kept')
        check(pg.inner_text('#v-prayer [data-geo-status]') == 'Tap to refresh', 'quiet refresh option shown')
        if state == 'prompt' and mode == 'live':
            pg.click('#v-prayer [data-loc=refresh]')
            pg.wait_for_timeout(250)
            check(pg.evaluate("__calls.geo===1 && __calls.watch===0"), 'one explicit request, no follow-up prompt')
            pg.evaluate("__visible('hidden'); __permission='granted'; __visible('visible')")
            pg.wait_for_function("__calls.watch===1", timeout=4000)
            check(pg.evaluate("__calls.geo===2"), 'automatic updates resume after a grant')
            pg.evaluate("__visible('hidden'); __permission='prompt'; __visible('visible')")
            pg.wait_for_timeout(250)
            check(pg.evaluate("__calls.geo===2 && __calls.watch===1 && __calls.cleared"), 'expired permission is not requested again')
            pg.evaluate("__permission='granted'; __geoStatus.dispatchEvent(new Event('change'))")
            pg.wait_for_function("__calls.watch===2", timeout=4000)
            check(pg.evaluate("__calls.geo===3"), 'permission returning restarts live updates without reopening')
            pg.evaluate("__calls.cleared=false; __permission='denied'; __geoStatus.dispatchEvent(new Event('change'))")
            pg.wait_for_function("__calls.cleared && GEO.watch===null", timeout=4000)
            check(pg.evaluate("__calls.geo===3"), 'revocation stops the watch without another request')
        if state == 'missing':
            pg.click('#v-prayer [data-loc=gps]')
            pg.click('[data-lm=live]')
            pg.wait_for_function('__calls.watch===1', timeout=4000)
            pg.evaluate('__fix({coords:{latitude:36.19,longitude:44.01}})')
            pg.wait_for_function("S.loc.fid === 77359", timeout=4000)
            check(pg.evaluate("__calls.watch===1 && __calls.geo===0"), 'one tap starts a single live watch without Permissions API')
        check(not errs, 'no errors while permission is unavailable: ' + str(errs))
        c.close()
    c, pg, errs = page('granted')
    calls = pg.evaluate('__calls')
    check(calls['geo'] == 1 and calls['watch'] == 1 and calls['age'] == 0, 'granted live choice requests one fresh fix and starts one watch')
    pg.evaluate("""() => {
      window.__old = __fix;
      __visible('hidden');
      window.__coords = {latitude:36.19,longitude:44.01};
    }""")
    check(pg.evaluate('__calls.cleared && __calls.geo === 1'), 'watch stops while hidden')
    pg.evaluate("__visible('visible'); window.dispatchEvent(new Event('pageshow'))")
    pg.wait_for_function("S.loc.fid === 77359",timeout=5000)
    pg.evaluate("__old({coords:{latitude:35.65,longitude:44.06}})")
    check(pg.evaluate("S.loc.fid === 77359 && __calls.geo === 2 && __calls.watch === 2"), 'rapid resume refreshes Erbil once and ignores stale fixes')
    pg.evaluate("__fix({coords:{latitude:35.6748,longitude:44.0707}})")
    check(pg.evaluate("S.loc.fid === 900002 && LS.get('settings',{}).loc.fid === 900002"), 'watch updates and saves new city')
    pg.evaluate("applyLoc('f:77359'); __fix({coords:{latitude:35.65,longitude:44.06}}); __visible('hidden'); __visible('visible')")
    pg.wait_for_timeout(200)
    check(pg.evaluate("S.loc.fid === 77359 && __calls.geo === 2 && S.locMode === 'off'"), 'manual choice wins and stops tracking')
    check(not errs, 'no errors during live updates: ' + str(errs))
    c.close()
    c, pg, errs = page('denied')
    check(pg.evaluate('__calls.geo === 0 && __calls.watch === 0'), 'denied permission respected')
    c.close()
    c, pg, errs = page('granted')
    calls = pg.evaluate('__calls')
    check(calls['geo'] + calls['watch'] >= 1, f"permission still granted → silent automatic update works (geo {calls['geo']}, watch {calls['watch']})")
    pg.evaluate("window.__coords={latitude:36.19,longitude:44.01}; __recover()")
    pg.wait_for_function("__calls.watch===2 && S.loc.fid===77359", timeout=5000)
    check(pg.evaluate("__calls.geo===2 && __calls.cleared"), 'a stalled watch is replaced and the city is refreshed')
    pg.evaluate("__visible('hidden'); __recover(); __geoStatus.dispatchEvent(new Event('change'))")
    check(pg.evaluate("__calls.geo===2 && __calls.watch===2"), 'old timer and permission callbacks are ignored while hidden')
    c.close()

    print('Compass')
    c, pg, errs = page('granted', hash='qibla')
    check(pg.evaluate('__calls.motionNoTap') == 0, 'app opened on the Qibla page: no request outside a tap')
    check(pg.evaluate('!CMP.denied && !CMP.on'), 'nothing marked as denied')
    pg.mouse.click(200, 400); pg.wait_for_timeout(300)
    check(pg.evaluate('CMP.on') is True, 'one tap anywhere starts the compass')
    c.close()
    c, pg, errs = page('granted', hash='home')
    pg.click('[data-go="qibla"]'); pg.wait_for_timeout(500)
    check(pg.evaluate('CMP.on') is True and pg.evaluate('__calls.motion') == 1, 'the tap that opens Qibla starts the compass (one tap, one question)')
    check(pg.evaluate('__calls.motionNoTap') == 0, 'never asked outside a tap')

    print('Whole session: how many system questions does the user see?')
    c2, pg2, errs2 = page('granted', hash='home')
    for step in ["document.querySelector('[data-go=\"qibla\"]').click()", "go('home')", "go('prayer')", "go('qibla')", "document.dispatchEvent(new Event('visibilitychange'))", "go('home')", "go('qibla')"]:
        if 'click' in step: pg2.click('[data-go="qibla"]')
        else: pg2.evaluate(step)
        pg2.wait_for_timeout(250)
        if pg2.evaluate("curView") == 'qibla': pg2.mouse.click(200, 300); pg2.wait_for_timeout(150)
    n = pg2.evaluate('__calls.motion')
    check(n == 1, f'one session (open Qibla, leave, come back, background/foreground, tap around): motion question shown {n}× — must be exactly 1')
    check(pg2.evaluate('__calls.geo + __calls.watch') <= 2 and pg2.evaluate("__calls.motionNoTap") == 0, 'no location question, nothing asked outside a tap')
    c2.close()

    print('Qibla page width')
    for hd in (0, 45, 135, 315):
        pg.evaluate(f'onOrient({{ webkitCompassHeading: {hd} }})'); pg.wait_for_timeout(350)
        bad = pg.evaluate("""() => { const W = document.documentElement.clientWidth, out = [];
          const clipped = el => { for (let a = el.parentElement; a && a.id !== 'v-qibla'; a = a.parentElement) { const cs = getComputedStyle(a); if (/hidden|clip/.test(cs.overflowX)) { const r = a.getBoundingClientRect(); if (r.left >= -1 && r.right <= W + 1) return true; } } return /hidden|clip/.test(getComputedStyle(document.getElementById('v-qibla')).overflowX); };
          for (const el of document.querySelectorAll('#v-qibla *')) { const r = el.getBoundingClientRect(); if (r.width && (r.right > W + 1 || r.left < -1) && !clipped(el)) out.push(el.tagName + '.' + (el.className.baseVal ?? el.className)); }
          return out; }""")
        check(not bad, f'compass turned {hd}°: nothing sticks out past the screen' + (f' ({bad[:3]})' if bad else ''))
    check(not errs, 'no page errors' + (': ' + '; '.join(errs[:3]) if errs else ''))
    c.close()
    b.close()
srv.shutdown()
print('\nFAILED: %d' % len(fails) if fails else '\nALL PASSED'); sys.exit(1 if fails else 0)
