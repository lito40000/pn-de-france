// Vigilance Météo-France sur la zone affichée : pastille sous « Sections » / « Ligne » (jaune, orange, rouge),
// détail par département en la touchant. Données : vigilance.json (mis à jour toutes les 30 min depuis le flux public).
(function(){
  const URL_V = 'https://raw.githubusercontent.com/lito40000/pn-de-france-web/main/vigilance.json';
  const COL = {2:['#f5d40f', '#1c1c00', 'jaune'], 3:['#ff8c1a', '#2a1200', 'orange'], 4:['#e5261f', '#fff', 'rouge']};
  const ICO = {'Vent violent':'💨', 'Orages':'⛈️', 'Pluie-inondation':'🌧️', 'Neige-verglas':'❄️', 'Avalanches':'🏔️', 'Canicule':'🌡️', 'Grand froid':'🥶', 'Vagues-submersion':'🌊', 'Brouillard':'🌫️', 'Feux de forêt':'🔥'};
  const esc = t => String(t == null ? '' : t).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
  let V = null;
  try { V = JSON.parse(localStorage.getItem('vig.data')); } catch(e){}

  const st = document.createElement('style');
  st.textContent = `
#vigChip{pointer-events:auto;display:none;align-items:center;gap:4px;flex:none;height:34px;padding:0 12px;border-radius:17px;border:0;font:700 13px system-ui,sans-serif;box-shadow:0 2px 8px rgba(0,0,0,.3);cursor:pointer;white-space:nowrap}
#vigChip.on{display:flex}
#vigM{position:fixed;inset:0;z-index:3000;background:rgba(0,0,0,.55);display:none;align-items:flex-end;justify-content:center}
#vigM.open{display:flex}
#vigM .box{background:#141f29;color:#eef3f7;border:1px solid #2a3b49;border-radius:20px 20px 0 0;width:100%;max-width:560px;max-height:85vh;overflow:auto;padding:18px 16px calc(18px + env(safe-area-inset-bottom,0px));font:15px system-ui,sans-serif}
#vigM h3{margin:0 0 10px;font-size:19px}
#vigM .d{border:1px solid #2a3b49;border-radius:14px;padding:12px;margin:8px 0;background:#0d1b26}
#vigM .d b{font-size:16px}
#vigM .ev{display:flex;align-items:center;gap:8px;margin-top:8px}
#vigM .lv{padding:3px 9px;border-radius:8px;font-weight:700;font-size:13px}
#vigM .muted{color:#8fa3b3;font-size:13px}
#vigM a{color:#4ea3ff}
#vigM button{width:100%;margin-top:12px;padding:13px;border-radius:14px;border:0;background:#2a3b49;color:#eef3f7;font:700 15px system-ui}`;
  document.head.appendChild(st);
  const chip = document.createElement('button'); chip.id = 'vigChip';
  const alertRow = () => { const ch = document.getElementById('chips'); if(ch) return ch; let r = document.getElementById('alertRow'); if(!r){ r = document.createElement('div'); r.id = 'alertRow'; r.style.cssText = 'position:absolute;z-index:1050;left:12px;right:70px;top:calc(118px + env(safe-area-inset-top,0px));display:flex;gap:6px;flex-wrap:wrap;pointer-events:none'; document.body.appendChild(r); } return r; };
  alertRow().appendChild(chip);
  const M = document.createElement('div'); M.id = 'vigM'; M.innerHTML = '<div class="box" id="vigBox"></div>'; document.body.appendChild(M);
  M.onclick = e => { if(e.target === M) M.classList.remove('open'); };
  const prev = window.closeSheetIfOpen;
  window.closeSheetIfOpen = function(){ if(M.classList.contains('open')){ M.classList.remove('open'); return true; } return prev ? prev() : false; };

  const now = () => Date.now() / 1000;
  const live = ev => ev.t !== 'Avalanches' && (!ev.to || ev.to > now());   // avalanches : pas utile pour la voie
  function inView(){
    if(!V || !V.depts || typeof map === 'undefined' || !map) return [];
    const b = map.getBounds().pad(0.15), c = map.getCenter(), out = [];
    for(const code in V.depts){
      const g = (V.geo || {})[code]; if(!g) continue;
      const bb = g.b; if(bb[0] > b.getNorth() || bb[2] < b.getSouth() || bb[1] > b.getEast() || bb[3] < b.getWest()) continue;
      const ev = V.depts[code].ev.filter(live); if(!ev.length) continue;
      out.push({code, n:g.n, l:Math.max(...ev.map(x => x.l)), ev, dist:Math.hypot(g.c[0] - c.lat, g.c[1] - c.lng)});
    }
    return out.sort((a, b) => b.l - a.l || a.dist - b.dist);
  }
  function draw(){
    const list = inView();
    if(!list.length){ chip.classList.remove('on'); return; }
    const top = list[0], col = COL[top.l] || COL[2], ev = top.ev[0];
    chip.style.background = col[0]; chip.style.color = col[1];
    chip.innerHTML = (ICO[ev.t] || '⚠️') + ' ' + esc(ev.t) + (list.length > 1 || top.ev.length > 1 ? ' +' : '');
    chip.title = 'Vigilance ' + col[2] + ' ' + ev.t + ' — ' + top.n;
    chip.classList.add('on');
  }
  const when = t => new Date(t * 1000).toLocaleString('fr-FR', {weekday:'short', day:'numeric', hour:'2-digit', minute:'2-digit'});
  function open(){
    const list = inView();
    const nFr = V && V.depts ? Object.values(V.depts).filter(d => d.ev.some(live) && d.l >= 3).length : 0;
    document.getElementById('vigBox').innerHTML = '<h3>⚠️ Vigilance météo</h3>' +
      (list.length ? list.map(d => '<div class="d"><b>' + esc(d.n) + ' (' + esc(d.code) + ')</b>' + d.ev.map(ev => { const c = COL[ev.l] || COL[2];
        return '<div class="ev"><span class="lv" style="background:' + c[0] + ';color:' + c[1] + '">' + c[2] + '</span>' + (ICO[ev.t] || '⚠️') + ' ' + esc(ev.t) +
          '<span class="muted">' + (ev.from && ev.from > now() ? ' · à partir de ' + when(ev.from) : '') + (ev.to ? ' · jusqu\'à ' + when(ev.to) : '') + '</span></div>'; }).join('') + '</div>').join('')
        : '<p>Pas de vigilance sur la zone affichée.</p>') +
      (nFr ? '<p class="muted">France : ' + nFr + ' département(s) en vigilance orange ou rouge.</p>' : '') +
      '<p class="muted">Source : Météo-France' + (V && V.updated ? ', relevé du ' + when(V.updated) : '') + '. Carte officielle : <a href="https://vigilance.meteofrance.fr" target="_blank">vigilance.meteofrance.fr</a></p>' +
      '<button id="vigX">Fermer</button>';
    document.getElementById('vigX').onclick = () => M.classList.remove('open');
    M.classList.add('open');
  }
  chip.onclick = open;
  async function load(){
    try {
      const r = await fetch(URL_V + '?t=' + Date.now(), {cache:'no-store'});
      if(r.ok){ V = await r.json(); try { localStorage.setItem('vig.data', JSON.stringify(V)); } catch(e){} }
    } catch(e){}
    draw();
  }
  window.PNV = {open, load};
  const hook = () => { if(typeof map !== 'undefined' && map && map.on){ map.on('moveend', draw); draw(); } else setTimeout(hook, 500); };
  hook();
  setTimeout(load, 2500);
  setInterval(() => { if(!document.hidden) load(); }, 15 * 60e3);
  document.addEventListener('visibilitychange', () => { if(!document.hidden) load(); });
})();
