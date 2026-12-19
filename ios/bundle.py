"""Create the offline reader and a DOM-free copy of its prayer engine for iOS."""
from pathlib import Path
import base64, gzip, json, re, shutil, sys
root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
html = (root/'index.html').read_text()

def part(start,end):
    i = html.index(start)
    return html[i:html.index(end,i)]
def patch(old,new):
    global html
    if html.count(old)!=1:
        raise RuntimeError('Update iOS integration for '+old[:55])
    html = html.replace(old,new)

raw = re.search(r'id="pt-data">([^<]+)',html)[1]
data = json.loads(gzip.decompress(base64.b64decode(raw)))
for columns in data['t'].values():
    for col in columns:
        for i in range(1,len(col)): col[i]+=col[i-1]
engine = '\n'.join([
    "let S; const save = () => {}, toast = () => {};",
    part('const CITIES = [','\n];')+'\n];',
    part('function distKm(', '\n'),
    part('const PT = (() =>', 'function loadPT()'),
    part('const ptName = l =>','function fmtT('),
    part('const nearestCity = ', '// Each foreground visit'),
    part('function remOccur(', 'function remNext('),
    'OPT.data = '+json.dumps(data, separators=(',',':'))+';',
    """OPT.data.byId = {};
    for (const city of [...OPT.data.locs,...PT_EXTRA]) {
      if (!OPT.data.byId[city[0]]) OPT.data.byId[city[0]] = city;
    }
    for (const city of PT_EXTRA) if (OPT.data.byId[city[0]] === city) OPT.data.locs.push(city);
    function plan(config, fix, nowMs) {
      S = config;
      if (fix) applyGeo(fix.lat,fix.lng,true);
      const events = [], today = new Date(nowMs);
      for (const r of S.alerts) {
        if (!S.loc || !r.anchor || S.muteUntil === -1) continue;
        for (const [y,m,d] of remDayList(today,14,true)) {
          const at = remOccur(r,y,m,d);
          if (!at || +at <= nowMs || +at < S.muteUntil) continue;
          events.push({at:+at,title:r.title,body:S.loc.name,silent:!!r.silent});
        }
      }
      events.sort((a,b)=>a.at-b.at);
      return {config:S,events:events.slice(0,60)};
    }"""])
(out/'Prayer.js').write_text(engine)

# Only the packaged version uses Core Location and local alerts.
patch(part('function refreshLocation(', 'function syncLocationVisibility('),
      (root/'ios'/'bridge.js').read_text()+'\n')
patch("const save = () => { LS.set('settings', S); pushSoon(); };",
      "const save = () => { LS.set('settings', S); sendSettings(); };")
patch('})); pushSoon(800); };','})); sendSettings(); };')
patch('  syncLocationVisibility();','  sendSettings();\n  syncLocationVisibility();')
patch("opt('live', 'qibla', 'Always use my location', 'Follows you the whole time AlQuran is open, and each time you come back to it.')",
      "opt('live', 'qibla', 'Always use my location', 'Allow iPhone to update prayer times after significant moves, even in the background.')")
patch("'<div class=\"locauto\">Always follows your location while the app is open</div>'",
      '''`<div id="iosTravel" class="locauto">${esc(window.travelStatus || 'Automatic location')}</div><button class="btn sm" onclick="iosPost('settings')">iPhone settings</button>`''')
patch('function pushInit() {','function pushInit() { return;')
patch('function updCard() {','function updCard() { return \'<div class="card">AlQuran · iPhone</div>\';')
patch('function pushCard() {','function pushCard() { return "";')
patch('async function requestNotif() {','async function requestNotif() { iosPost("notifications"); return "default";')
patch(part('<div><b>How alerts reach you</b>', '<div class="row" style="margin-top:10px"><label class="f" style="margin:0">Sound'),
      """<div><b>iPhone prayer alerts</b><p>Enable notifications and turn on the prayer reminders below. Travel updates need Always location access. Reopen periodically to refill the next 60 alerts.</p>
      <button class="btn sm pri" data-x="notif">Allow notifications</button>
      <button class="btn sm" onclick="iosPost('settings')">iPhone settings</button></div></div>
      """)
html = html.replace('Prayer, azkar and Quran reminders. Turn on what you want, then add them to your Calendar for alarms that ring even when AlQuran is closed.',
      'Prayer-based alerts are scheduled on this iPhone. For other reminders, use Calendar below.')
patch("if (t.checked) remTick(new Date(), true);", "if (t.checked) { remTick(new Date(), true); if (remList().some(r=>r.id===id && r.anchor)) iosPost('notifications'); }")
# Some WebKit releases expose local scheme responses with status zero.
# Retain both the decompression and ayah-count checks on the bundled bytes.
old = "if (!r.ok) throw new Error('Could not load ' + id"
assert html.count(old) == 2
html = html.replace(old, "if (!r.ok && !(r.status===0 && location.protocol==='alquran:' && r.type!=='opaque')) throw new Error('Could not load ' + id")
patch('window.__PWA__=1','window.__PWA__=0')
(out/'index.html').write_text(html)
for folder in ['data','fonts','icons']:
    shutil.copytree(root/folder,out/folder,dirs_exist_ok=True)
shutil.copy2(root/'manifest.webmanifest',out)
if sys.platform == "darwin" and out.parent.suffix == ".app":
    import subprocess
    shutil.copyfile(root/'ios/PrivacyInfo.xcprivacy',out.parent/'PrivacyInfo.xcprivacy')
    icon = root/'icons/apple-touch-icon.png'
    shutil.copyfile(icon,out.parent/'AppIcon60@3x.png')
    subprocess.run(['/usr/bin/sips','-z','120','120',str(icon),'--out',str(out.parent/'AppIcon60@2x.png')],check=True)
