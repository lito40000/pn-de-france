// Prochains trains voyageurs dans les gares du secteur (données ouvertes SNCF, relevé toutes les 10 min par le serveur de fabrication).
// - fiche d'une gare : prochains départs, retards, suppressions ;
// - pastille sur la carte quand des trains sont supprimés ou très en retard dans le secteur.
// Horaires indicatifs : ne remplacent jamais les procédures de sécurité.
(function(){
  const TOPIC = 'pnfr_trains_4b90199a00d648d595248b20';
  const esc = t => String(t == null ? '' : t).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
  const norm = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase().replace(/[^A-Z]/g, '');
  let T = null;
  try { T = JSON.parse(localStorage.getItem('trains.data')); } catch(e){}

  const st = document.createElement('style');
  st.textContent = `
#trainsBox{margin:10px 0 4px}
#trainsBox h4{margin:6px 0 8px;font:700 15px system-ui,sans-serif;display:flex;justify-content:space-between;align-items:baseline}
#trainsBox h4 small{font-weight:500;color:#8fa3b3;font-size:12px}
#trainsBox .tr{display:flex;align-items:center;gap:10px;padding:9px 10px;border:1px solid var(--line,#2a3b49);border-radius:12px;margin:6px 0}
#trainsBox .tr .h{font:800 17px system-ui;min-width:52px}
#trainsBox .tr .h s{display:block;font:500 12px system-ui;color:#8fa3b3}
#trainsBox .tr .w{flex:1;min-width:0}
#trainsBox .tr .w b{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#trainsBox .tr .w span{font-size:12px;color:#8fa3b3}
#trainsBox .bd{padding:3px 8px;border-radius:8px;font:700 12px system-ui;white-space:nowrap}
#trainsBox .ok{background:#1f7a3f;color:#fff}#trainsBox .late{background:#ff8c1a;color:#1a0d00}#trainsBox .ko{background:#e5261f;color:#fff}
#trainsBox .muted{color:#8fa3b3;font-size:12px;margin:6px 0}
#trChip{pointer-events:auto;display:none;align-items:center;gap:4px;flex:none;height:34px;padding:0 12px;border-radius:17px;border:0;background:#e5261f;color:#fff;font:700 13px system-ui,sans-serif;box-shadow:0 2px 8px rgba(0,0,0,.3)}
#trChip.on{display:flex}`;
  document.head.appendChild(st);
  const alertRow = () => { const ch = document.getElementById('chips'); if(ch) return ch; let r = document.getElementById('alertRow'); if(!r){ r = document.createElement('div'); r.id = 'alertRow'; r.style.cssText = 'position:absolute;z-index:1050;left:12px;right:70px;top:calc(118px + env(safe-area-inset-top,0px));display:flex;gap:6px;flex-wrap:wrap;pointer-events:none'; document.body.appendChild(r); } return r; };
  const chip = document.createElement('button'); chip.id = 'trChip'; { const r = alertRow(), lb = document.getElementById('lineBtn'); if(lb && lb.parentNode === r) lb.after(chip); else r.appendChild(chip); }

  const fresh = () => T && T.updated && Date.now() / 1000 - T.updated < 45 * 60;
  const upcoming = g => (g.deps || []).filter(d => !d.t || d.t > Date.now() / 1000 - 120);
  const age = () => { const m = Math.round((Date.now() / 1000 - T.updated) / 60); return m < 1 ? 'à l\'instant' : 'il y a ' + m + ' min'; };
  function findGare(p){
    if(!T || !T.gares || !p) return null;
    const n = norm(p.title);
    let best = T.gares.find(g => norm(g.n) === n);
    if(!best) best = T.gares.find(g => Math.hypot(g.lat - p.lat, g.lon - p.lon) < 0.01);
    return best || null;
  }
  function row(d){
    const bd = d.x === 'supprimé' ? '<span class="bd ko">Supprimé</span>'
      : d.d >= 5 ? '<span class="bd late">+' + d.d + ' min</span>'
      : d.x ? '<span class="bd late">' + esc(d.x) + '</span>' : '<span class="bd ok">À l\'heure</span>';
    return '<div class="tr"><div class="h">' + esc(d.h) + (d.d >= 1 && d.b && d.b !== d.h ? '<s>' + esc(d.b) + '</s>' : '') + '</div>' +
      '<div class="w"><b>→ ' + esc(d.dir || '?') + '</b><span>' + esc([d.mode, d.num].filter(Boolean).join(' ')) + (d.msg ? ' · ' + esc(d.msg) : '') + '</span></div>' + bd + '</div>';
  }
  function sheet(p){
    let box = document.getElementById('trainsBox');
    const g = p && p.kind === 'poi' && /^GARE/i.test(p.title || '') ? findGare(p) : null;
    if(!g && !(p && p.kind === 'poi' && /^GARE/i.test(p.title || ''))){ if(box) box.remove(); return; }
    if(!box){
      box = document.createElement('div'); box.id = 'trainsBox';
      const anchor = document.getElementById('incBtn');
      if(anchor && anchor.parentNode) anchor.parentNode.insertBefore(box, anchor); else return;
    }
    if(!g || !fresh()){ box.innerHTML = '<h4>🚆 Prochains départs</h4><p class="muted">Horaires indisponibles pour le moment.</p>'; return; }
    const deps = upcoming(g).slice(0, 8);
    box.innerHTML = '<h4>🚆 Prochains départs <small>relevé ' + age() + '</small></h4>' +
      (deps.length ? deps.map(row).join('') : '<p class="muted">Aucun départ dans les 4 prochaines heures.</p>') +
      '<p class="muted">Trains voyageurs seulement (pas de fret). Indicatif : ne remplace pas les procédures.</p>';
  }
  // Onglet rouge « 🚆 Trains » toujours là : horaires de toutes les gares, trains supprimés / en retard en premier.
  // Onglet « Ma Gare SNCF » : ouvre l'appli officielle de la SNCF (tableau des départs, voies), sinon sa page Play Store.
  const MAGARE = 'com.sncf.digitalfactory.AppliGares';
  function chipDraw(){
    chip.innerHTML = '<img src="train-logo.png" alt="" style="width:24px;height:24px;border-radius:50%;margin-left:-6px;flex:none">Horaires gare';
    chip.style.background = '#b3261e'; chip.style.color = '#fff';
    chip.classList.add('on');
  }
  // Horaires officiels de la gare (site SNCF Gares & Connexions, même contenu que Ma Gare SNCF : départs, arrivées, voies),
  // ouverts directement dans l'appli. Choix de la gare ; la dernière choisie est proposée en premier.
  const slug = n => n.replace(/^Gare (de |d'|du |des )?/i, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const gareUrl = n => 'https://www.garesetconnexions.sncf/fr/gares-services/' + slug(n) + '/horaires';
  chip.onclick = () => {
    const names = new Map();
    (T && T.gares || []).forEach(g => names.set(slug(g.n), g.n.replace(/^Gare (de |d'|du |des )?/i, '')));
    if(typeof PN !== 'undefined') PN.forEach(p => { if(p.kind === 'poi' && /^GARE/i.test(p.title || '')){ const n = p.title.replace(/^GARE\s+(DE\s+|D'|DU\s+|DES\s+)?/i, '').toLowerCase().replace(/(^|[\s-])\S/g, c => c.toUpperCase()); names.set(slug(n), n); } });
    let last = ''; try { last = localStorage.getItem('magare.last') || ''; } catch(e){}
    const list = [...names].sort((a, b) => (b[0] === last) - (a[0] === last) || a[1].localeCompare(b[1], 'fr'));
    let m = document.getElementById('trM');
    if(!m){ m = document.createElement('div'); m.id = 'trM'; m.style.cssText = 'position:fixed;inset:0;z-index:3000;background:rgba(0,0,0,.55);display:flex;align-items:flex-end;justify-content:center'; document.body.appendChild(m); m.onclick = e => { if(e.target === m) m.remove(); }; }
    m.innerHTML = '<div style="background:#141f29;color:#eef3f7;border-radius:20px 20px 0 0;width:100%;max-width:560px;max-height:85vh;overflow:auto;padding:18px 16px calc(18px + env(safe-area-inset-bottom,0px));font:15px system-ui">' +
      '<h3 style="margin:0 0 4px;display:flex;align-items:center;gap:8px"><img src="train-logo.png" alt="" style="width:30px;height:30px;border-radius:50%">Horaires en gare</h3>' +
      '<p style="color:#8fa3b3;font-size:12px;margin:0 0 10px">Départs, arrivées et voies — site officiel SNCF Gares &amp; Connexions</p>' +
      list.map(([k, n]) => '<button data-k="' + esc(k) + '" data-n="' + esc(n) + '" style="display:block;width:100%;text-align:left;margin:6px 0;padding:13px 14px;border-radius:12px;border:1px solid #2a3b49;background:' + (k === last ? '#3a1512' : '#0d1b26') + ';color:#eef3f7;font:700 16px system-ui">🚉 ' + esc(n) + '</button>').join('') +
      '<button id="mgApp" style="width:100%;margin-top:10px;padding:12px;border-radius:14px;border:0;background:#2a3b49;color:#eef3f7;font:600 14px system-ui">Ouvrir l\'appli Ma Gare SNCF</button></div>';
    m.querySelectorAll('[data-k]').forEach(b => b.onclick = () => { try { localStorage.setItem('magare.last', b.dataset.k); } catch(e){} m.remove(); location.href = gareUrl(b.dataset.n); });
    document.getElementById('mgApp').onclick = () => { m.remove(); try { if(window.PNApp && PNApp.open(MAGARE)) return; } catch(e){} location.href = 'market://details?id=' + MAGARE; };
  };
  const oldList = () => {
    const bad = [];
    for(const g of T.gares || []) for(const d of upcoming(g)) if(d.x === 'supprimé' || d.d >= 15) bad.push([g, d]);
    const list = (T.gares || []).filter(g => upcoming(g).length).sort((a, b) => (a.add ? 1 : 0) - (b.add ? 1 : 0) || a.n.localeCompare(b.n, 'fr'));
    let m = document.getElementById('trM');
    if(!m){ m = document.createElement('div'); m.id = 'trM'; m.style.cssText = 'position:fixed;inset:0;z-index:3000;background:rgba(0,0,0,.55);display:flex;align-items:flex-end;justify-content:center'; document.body.appendChild(m); m.onclick = e => { if(e.target === m) m.remove(); }; }
    m.innerHTML = '<div style="background:#141f29;color:#eef3f7;border-radius:20px 20px 0 0;width:100%;max-width:560px;max-height:88vh;overflow:auto;padding:18px 16px calc(18px + env(safe-area-inset-bottom,0px));font:15px system-ui"><h3 style="margin:0 0 4px;display:flex;align-items:center;gap:8px"><img src="train-logo.png" alt="" style="width:30px;height:30px;border-radius:50%">Horaires des trains</h3><p style="color:#8fa3b3;font-size:12px;margin:0 0 6px">Relevé ' + age() + ' · données ouvertes SNCF · voyageurs seulement</p><div id="trainsBox">' +
      (bad.length ? '<h4 style="color:#ff8a80">⚠ Supprimés / en retard</h4>' + bad.map(([g, d]) => '<div class="muted" style="margin-top:8px">' + esc(g.n.replace(/^Gare (de |d'|du )/i, '')) + '</div>' + row(d)).join('') : '') +
      list.map(g => '<details' + (g.add ? '' : ' open') + ' style="margin-top:10px"><summary style="font-weight:700;cursor:pointer">' + esc(g.n.replace(/^Gare (de |d'|du )/i, '')) + ' <span class="muted">· ' + upcoming(g).length + ' départs</span></summary>' + upcoming(g).slice(0, 6).map(row).join('') + '</details>').join('') +
      '</div><button style="width:100%;margin-top:12px;padding:13px;border-radius:14px;border:0;background:#2a3b49;color:#eef3f7;font:700 15px system-ui" onclick="document.getElementById(\'trM\').remove()">Fermer</button></div>';
  };
  async function load(){
    try {
      const r = await fetch('https://ntfy.sh/' + TOPIC + '/json?poll=1&since=40m', {cache:'no-store'});
      if(!r.ok) return;
      let url = null;
      for(const line of (await r.text()).split('\n')){ try { const m = JSON.parse(line); if(m.attachment && m.attachment.url) url = m.attachment.url; } catch(e){} }
      if(!url) return;
      const j = await (await fetch(url, {cache:'no-store'})).json();
      if(j && j.gares){ T = j; try { localStorage.setItem('trains.data', JSON.stringify(T)); } catch(e){} }
    } catch(e){}
    chipDraw(); drawGares();
    if(window.SHEET_P && document.getElementById('trainsBox')) sheet(window.SHEET_P);
  }
  // Gares bien visibles sur la carte : pastille 🚆 avec le nom et le prochain départ ; touche = fiche avec les horaires.
  const gst = document.createElement('style');
  gst.textContent = '.garemk{display:inline-flex;align-items:center;gap:4px;white-space:nowrap;transform:translate(-6px,-50%);color:#0b3f78;font:700 11px system-ui,sans-serif;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff}.garemk b{flex:none;width:11px;height:11px;border-radius:3px;background:#0b5cad;border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.4)}.garemk span{display:none}.garemk i{display:none;font-style:normal;background:#0b5cad;color:#fff;border-radius:5px;padding:0 4px;font-size:10px;text-shadow:none}.gz .garemk span,.gz .garemk i{display:inline}.garemk i.late{background:#ff8c1a;color:#1a0d00}.garemk i.ko{background:#e5261f;color:#fff}';
  document.head.appendChild(gst);
  let gLayer = null;
  function drawGares(){
    if(gLayer){ gLayer.clearLayers(); }
    return;   // pastilles des gares retirées de la carte (demande) ; horaires toujours dans la fiche d'une gare
    if(typeof map === 'undefined' || !map || typeof PN === 'undefined' || !PN.length) return;
    if(!gLayer) gLayer = L.layerGroup().addTo(map);
    gLayer.clearLayers();
    PN.forEach((p, i) => {
      if(p.kind !== 'poi' || !/^GARE/i.test(p.title || '')) return;
      const name = p.title.replace(/^GARE\s+(DE\s+|D'|DU\s+|DES\s+)?/i, '').toLowerCase().replace(/(^|[\s-])\S/g, c => c.toUpperCase());
      const g = fresh() ? findGare(p) : null, nx = g ? upcoming(g)[0] : null;
      const tag = nx ? '<i class="' + (nx.x === 'supprimé' ? 'ko' : nx.d >= 5 ? 'late' : '') + '">' + esc(nx.h) + '</i>' : '';
      L.marker([p.lat, p.lon], {zIndexOffset:4000, icon:L.divIcon({className:'', iconSize:[0, 0], html:'<div class="garemk"><b></b><span>' + esc(name) + '</span>' + tag + '</div>'})})
        .on('click', () => { try { openSheet(i); } catch(e){} }).addTo(gLayer);
    });
    // autres gares des lignes (Pau, Lourdes, Tarbes, Bayonne, Dax…) : fiche horaires directe
    if(T && T.gares) T.gares.forEach(g => {
      if(!g.add) return;
      const name = g.n.replace(/^Gare de\s+/i, '');
      const nx = fresh() ? upcoming(g)[0] : null;
      const tag = nx ? '<i class="' + (nx.x === 'supprimé' ? 'ko' : nx.d >= 5 ? 'late' : '') + '">' + esc(nx.h) + '</i>' : '';
      L.marker([g.lat, g.lon], {zIndexOffset:3900, icon:L.divIcon({className:'', iconSize:[0, 0], html:'<div class="garemk"><b></b><span>' + esc(name) + '</span>' + tag + '</div>'})})
        .on('click', () => gareModal(g)).addTo(gLayer);
    });
  }
  function gareModal(g){
    const deps = fresh() ? upcoming(g).slice(0, 10) : [];
    let m = document.getElementById('trM');
    if(!m){ m = document.createElement('div'); m.id = 'trM'; m.style.cssText = 'position:fixed;inset:0;z-index:3000;background:rgba(0,0,0,.55);display:flex;align-items:flex-end;justify-content:center'; document.body.appendChild(m); m.onclick = e => { if(e.target === m) m.remove(); }; }
    m.innerHTML = '<div style="background:#141f29;color:#eef3f7;border-radius:20px 20px 0 0;width:100%;max-width:560px;max-height:85vh;overflow:auto;padding:18px 16px calc(18px + env(safe-area-inset-bottom,0px));font:15px system-ui"><h3 style="margin:0 0 6px">🚆 ' + esc(g.n) + '</h3><div id="trainsBox">' +
      (!fresh() ? '<p class="muted">Horaires indisponibles pour le moment.</p>' : deps.length ? '<h4>Prochains départs <small>relevé ' + age() + '</small></h4>' + deps.map(row).join('') : '<p class="muted">Aucun départ dans les 4 prochaines heures.</p>') +
      '<p class="muted">Trains voyageurs seulement (pas de fret). Indicatif : ne remplace pas les procédures.</p></div>' +
      '<button style="width:100%;padding:13px;border-radius:14px;border:0;background:#2a3b49;color:#eef3f7;font:700 15px system-ui" onclick="document.getElementById(\'trM\').remove()">Fermer</button></div>';
  }
  const zoomCls = () => { try { document.body.classList.toggle('gz', map.getZoom() >= 12); } catch(e){} };
  window.PNT = {sheet, load, drawGares};
  const waitPN = () => { if(typeof PN !== 'undefined' && PN.length && typeof map !== 'undefined' && map){ drawGares(); zoomCls(); map.on('zoomend', zoomCls); } else setTimeout(waitPN, 700); };
  waitPN();
  chipDraw();
  setTimeout(load, 3000);
  setInterval(() => { if(!document.hidden) load(); }, 5 * 60e3);
  document.addEventListener('visibilitychange', () => { if(!document.hidden) load(); });
})();
