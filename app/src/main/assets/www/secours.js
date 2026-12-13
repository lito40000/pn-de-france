// Bouton SOS : appeler les secours en donnant l'adresse la plus proche (Base Adresse Nationale),
// les coordonnées GPS et le PN / PK le plus proche — à lire au téléphone.
(function(){
  const $ = id => document.getElementById(id);
  const esc = t => String(t == null ? '' : t).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
  const st = document.createElement('style');
  st.textContent = `
.ctrls button.sos{background:#d00;border-color:#fff;color:#fff;font:900 13px system-ui,sans-serif;letter-spacing:.5px}
#sosM{position:fixed;inset:0;z-index:3100;background:rgba(0,0,0,.6);display:none;align-items:flex-end;justify-content:center}
#sosM.open{display:flex}
#sosM .box{background:#141f29;color:#eef3f7;border-radius:20px 20px 0 0;width:100%;max-width:560px;max-height:90vh;overflow:auto;padding:18px 16px calc(18px + env(safe-area-inset-bottom,0px));font:15px system-ui,sans-serif}
#sosM h3{margin:0 0 10px;font-size:19px}
#sosM .adr{font-size:20px;font-weight:800;line-height:1.3;margin:4px 0}
#sosM .muted{color:#8fa3b3;font-size:13px}
#sosM .blk{border:1px solid #2a3b49;border-radius:14px;padding:12px;margin:8px 0;background:#0d1b26}
#sosM .row{display:flex;gap:8px;margin-top:10px}
#sosM .row a,#sosM .row button{flex:1;text-align:center;text-decoration:none;padding:14px 6px;border-radius:14px;border:0;font:800 16px system-ui;cursor:pointer}
#sosM .c112{background:#d00;color:#fff}#sosM .c18{background:#e8590c;color:#fff}#sosM .c15{background:#1971c2;color:#fff}
#sosM .gray{background:#2a3b49;color:#eef3f7;font-size:15px!important}`;
  document.head.appendChild(st);
  const btn = document.createElement('button'); btn.className = 'sos'; btn.id = 'sosBtn'; btn.setAttribute('aria-label', 'Appeler les secours'); btn.textContent = 'SOS';
  const ctrls = $('ctrls'); if(ctrls) ctrls.insertBefore(btn, ctrls.firstChild);
  const M = document.createElement('div'); M.id = 'sosM'; M.innerHTML = '<div class="box" id="sosBox"></div>'; document.body.appendChild(M);
  M.onclick = e => { if(e.target === M) M.classList.remove('open'); };
  const prev = window.closeSheetIfOpen;
  window.closeSheetIfOpen = function(){ if(M.classList.contains('open')){ M.classList.remove('open'); return true; } return prev ? prev() : false; };

  const dkm = (a, b, c, d) => Math.hypot((d - b) * 111.32 * Math.cos(a * Math.PI / 180), (c - a) * 110.54);
  function where(cb){
    // 1) position déjà connue ; 2) GPS du téléphone (Android en direct, 6 s max) ; 3) point de la fiche ; 4) centre de la carte
    let done = false;
    const give = (la, lo, src) => { if(done) return; done = true; cb(la, lo, src); };
    const fallback = () => {
      const sh = document.getElementById('sheet');
      const p = window.SHEET_P && sh && sh.classList.contains('open') ? window.SHEET_P : null;
      if(p) give(+p.lat, +p.lon, 'point sélectionné (GPS indisponible)');
      else { const c = map.getCenter(); give(c.lat, c.lng, 'centre de la carte (GPS indisponible)'); }
    };
    try { if(typeof meMarker !== 'undefined' && meMarker){ const ll = meMarker.getLatLng(); return give(ll.lat, ll.lng, 'ta position GPS'); } } catch(e){}
    setTimeout(fallback, 6000);
    if(window.PNLoc){
      const prevPos = window.onNativePos, prevErr = window.onNativeLocErr;
      window.onNativePos = (la, lo, acc) => { window.onNativePos = prevPos; if(prevPos) prevPos(la, lo, acc); give(la, lo, 'ta position GPS (± ' + Math.round(acc) + ' m)'); };
      window.onNativeLocErr = msg => { window.onNativeLocErr = prevErr; if(prevErr) prevErr(msg); fallback(); };
      try { PNLoc.start(); } catch(e){ fallback(); }
      return;
    }
    if(!navigator.geolocation) return fallback();
    navigator.geolocation.getCurrentPosition(pos => give(pos.coords.latitude, pos.coords.longitude, 'ta position GPS (± ' + Math.round(pos.coords.accuracy) + ' m)'),
      fallback, {enableHighAccuracy:false, timeout:5000, maximumAge:600000});
  }
  async function address(lat, lon){
    const urls = ['https://data.geopf.fr/geocodage/reverse?index=address&limit=1&lon=' + lon + '&lat=' + lat,
                  'https://api-adresse.data.gouv.fr/reverse/?limit=1&lon=' + lon + '&lat=' + lat];
    for(const u of urls){
      try {
        const ac = new AbortController(), tm = setTimeout(() => ac.abort(), 4000);
        const r = await fetch(u, {signal:ac.signal}); clearTimeout(tm); if(!r.ok) continue;
        const f = ((await r.json()).features || [])[0]; if(!f) continue;
        const g = f.geometry.coordinates;
        return {label:f.properties.label, dist:dkm(lat, lon, g[1], g[0])};
      } catch(e){}
    }
    return null;
  }
  function nearPN(lat, lon){
    if(typeof PN === 'undefined') return null;
    let best = null;
    for(const p of PN){ if(p.kind === 'poi') continue; const d = dkm(lat, lon, p.lat, p.lon); if(!best || d < best.d) best = {p, d}; }
    return best && best.d < 5 ? best : null;
  }
  async function open(){
    const calls = '<div class="row"><a class="c112" href="tel:112">📞 112</a><a class="c18" href="tel:18">🚒 18</a><a class="c15" href="tel:15">🚑 15</a></div>';
    $('sosBox').innerHTML = '<h3>🆘 Appeler les secours</h3>' + calls + '<p class="muted">Recherche de ta position et de l\'adresse…</p>';
    M.classList.add('open');
    where(async (lat, lon, src) => {
      const n = nearPN(lat, lon);
      $('sosBox').innerHTML = '<h3>🆘 Appeler les secours</h3>' + calls + '<p class="muted">Recherche de l\'adresse…</p>';
      const a = await address(lat, lon);
      const gps = lat.toFixed(5) + ', ' + lon.toFixed(5);
      const pnTxt = n ? n.p.title + (n.p.ligne && n.p.ligne !== '—' ? ', ligne ' + n.p.ligne : '') + (n.p.pk && n.p.pk !== '—' ? ', PK ' + String(n.p.pk).replace('≈ ', '') : '') + (n.d > 0.05 ? ' (à ' + (n.d < 1 ? Math.round(n.d * 1000) + ' m' : n.d.toFixed(1) + ' km') + ')' : '') : '';
      const text = 'Urgence voie ferrée. ' + (a ? 'Adresse la plus proche : ' + a.label + '. ' : '') + 'Coordonnées GPS : ' + gps + '.' + (pnTxt ? ' Repère SNCF : ' + pnTxt + '.' : '');
      $('sosBox').innerHTML = '<h3>🆘 Appeler les secours</h3>' +
        '<div class="blk"><div class="muted">Adresse la plus proche à donner</div><div class="adr">' + (a ? esc(a.label) : 'Adresse introuvable — donne les coordonnées GPS') + '</div>' +
          (a && a.dist > 0.05 ? '<div class="muted">à environ ' + (a.dist < 1 ? Math.round(a.dist * 1000) + ' m' : a.dist.toFixed(1) + ' km') + ' de ta position</div>' : '') + '</div>' +
        '<div class="blk"><div class="muted">Coordonnées GPS</div><b>' + gps + '</b>' + (pnTxt ? '<div class="muted" style="margin-top:6px">Repère SNCF : ' + esc(pnTxt) + '</div>' : '') +
          '<div class="muted" style="margin-top:6px">Position : ' + esc(src) + '</div></div>' +
        '<div class="row"><a class="c112" href="tel:112">📞 112</a><a class="c18" href="tel:18">🚒 18</a><a class="c15" href="tel:15">🚑 15</a></div>' +
        '<div class="row"><button class="gray" id="sosCopy">Copier le texte</button><button class="gray" id="sosX">Fermer</button></div>' +
        '<p class="muted">Pense aussi à appliquer tes procédures SNCF (alerte, protection).</p>';
      $('sosX').onclick = () => M.classList.remove('open');
      $('sosCopy').onclick = async () => { try { await navigator.clipboard.writeText(text); $('sosCopy').textContent = 'Copié ✓'; } catch(e){ prompt('Texte à copier :', text); } };
    });
  }
  btn.onclick = open;
  window.PNSOS = {open};
})();
