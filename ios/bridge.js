// This file is included only in the locally bundled iPhone reader.
function iosPost(action,payload={}) {
  window.webkit.messageHandlers.prayer.postMessage({action,...payload});
}
function sendSettings() {
  const {locMode,loc,method,asr,highLat,adj,ptOfficial,ptSource='default',muteUntil=0}=S;
  const alerts = remList().filter(r=>r.on && r.anchor && !r.hfast).map(r=>({
    title:S.lang==='ar' && r.ar ? r.ar : L(r.title), anchor:r.anchor, days:r.days||[],
    offset:r.offset||0, silent:r.mode==='silent'
  }));
  iosPost('config',{config:{locMode,loc,method,asr,highLat,adj,ptOfficial,ptSource,muteUntil,alerts}});
}
let iosPending;
function refreshLocation(manual=false,after,fail) {
  if (!manual && !['always','live'].includes(S.locMode)) return;
  iosPending = {mode:S.locMode,after,fail};
  iosPost('locate',{manual});
}
window.iosFix = async (lat,lng,mode) => {
  await loadPT();
  if (mode!==S.locMode || mode==='off' || !mode) return;
  const pending=iosPending;
  iosPending=null;
  drawGeoStatus('Location checked', Date.now());
  if (pending?.mode===mode && pending.after) { applyGeo(lat,lng); pending.after(); }
  else locMoved(lat,lng);
};
window.iosNotice = msg => {
  toast(msg);
  if(iosPending?.fail) iosPending.fail();
  iosPending=null;
};
window.iosStatus = text => {
  window.travelStatus = text;
  const el = document.getElementById('iosTravel');
  if (el) el.textContent=text;
};

window.iosRestore = (loc, prefs = {}) => {
  if (S.locMode !== 'live') return;
  const fields = ['method','asr','highLat','ptOfficial','ptSource'];
  if (JSON.stringify(loc) === JSON.stringify(S.loc) && fields.every(k=>prefs[k]===S[k])) return;
  for(const k of fields) if (k in prefs) S[k]=prefs[k];
  S.loc = loc;
  LS.set('settings', S);
  if (['home','prayer','board','qibla'].includes(curView)) RENDER[curView]();
};
