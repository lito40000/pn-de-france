// Incidents signalés par l'équipe : Caténaire, Voie, SE, Arbre(s) tombé(s).
// Un incident se signale depuis un PK pointé sur la carte (toucher la voie, ou un PN) : ligne + PK + hecto.
// Il part CHIFFRÉ sur un canal commun (ntfy.sh) ; chaque téléphone qui a l'appli le reçoit en notification
// (Android : veille de l'appli, même fermée) et le voit sur la carte, avec remarques et photo.
(function(){
  const NTFY = 'https://ntfy.sh/';
  const TYPES = [
    {t:'catenaire', name:'Caténaire', ico:'⚡', col:'#f2b705'},
    {t:'voie', name:'Voie', ico:'🛤️', col:'#ff5a4e'},
    {t:'se', name:'SE', ico:'🚦', col:'#4ea3ff'},
    {t:'arbre', name:'Arbre(s) tombé(s)', ico:'🌳', col:'#3fbf6f'}
  ];
  const TY = Object.fromEntries(TYPES.map(x => [x.t, x]));
  const SHOW_MS = 48 * 3600e3;              // un incident non levé reste affiché 48 h
  const $ = id => document.getElementById(id);
  const ls = {get(k){ try { return localStorage.getItem(k); } catch(e){ return null; } },
              set(k, v){ try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch(e){} }};
  const esc = t => String(t == null ? '' : t).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
  const enc = new TextEncoder(), dec = new TextDecoder();
  const b64 = u => { let s = ''; u = new Uint8Array(u); for(let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]); return btoa(s); };
  const unb64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const hex = u => Array.from(new Uint8Array(u), x => x.toString(16).padStart(2, '0')).join('');
  const say = t => { const c = $('count'); if(c) c.textContent = t; };

  // ---------- style ----------
  const css = document.createElement('style');
  css.textContent = `
.ctrls button.inc{background:#b3261e;border-color:#ff8a80;color:#fff;font-size:22px;position:relative}
.ctrls button.inc i{position:absolute;top:-4px;right:-4px;min-width:16px;height:16px;box-sizing:border-box;border-radius:8px;background:#fff;color:#b3261e;border:1.5px solid #b3261e;font:800 10px/13px system-ui;font-style:normal;padding:0 3px;text-align:center;display:none}
.ctrls button.inc.has i{display:block}
.incbtn{display:block;width:100%;margin:10px 0 4px;padding:13px;border:0;border-radius:14px;background:#b3261e;color:#fff;font:700 16px system-ui,sans-serif;cursor:pointer}
.incbtn:active{transform:scale(.98)}
#incM{position:fixed;inset:0;z-index:3000;background:rgba(0,0,0,.55);display:none;align-items:flex-end;justify-content:center}
#incM.open{display:flex}
#incM .box{background:#141f29;color:#eef3f7;border:1px solid #2a3b49;border-radius:20px 20px 0 0;width:100%;max-width:560px;max-height:88vh;overflow:auto;padding:18px 16px calc(18px + env(safe-area-inset-bottom,0px));font:15px system-ui,sans-serif;box-shadow:0 -10px 40px rgba(0,0,0,.5)}
#incM h3{margin:0 0 4px;font-size:19px}
#incM .where{color:#ffb02e;font-weight:700;margin-bottom:12px}
#incM .types{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0}
#incM .types button{padding:16px 8px;border-radius:14px;border:2px solid #2a3b49;background:#0d1b26;color:#eef3f7;font:700 16px system-ui;cursor:pointer}
#incM .types button b{display:block;font-size:26px;margin-bottom:4px}
#incM .types button.on{border-color:#ff5a4e;background:#3a1512}
#incM textarea,#incM input{width:100%;box-sizing:border-box;margin:6px 0;padding:11px;border-radius:12px;border:1px solid #2a3b49;background:#0d1b26;color:#eef3f7;font:15px system-ui}
#incM textarea{min-height:70px;resize:vertical}
#incM select{width:100%;margin:8px 0;padding:14px 12px;border-radius:12px;border:2px solid #ff5a4e;background:#0d1b26;color:#eef3f7;font:700 17px system-ui;appearance:auto}
#incM .phbtn{display:block;text-align:center;margin:6px 0;padding:13px;border-radius:12px;border:1px dashed #8fa3b3;color:#eef3f7;font-weight:700;cursor:pointer}
#incM .phbtn input{display:none}
#incM .pv{position:relative;margin:6px 0}#incM .pv img,#incM img.ph{width:100%;border-radius:12px;display:block}
#incM .pv button{position:absolute;top:8px;right:8px;width:34px;height:34px;border-radius:17px;border:0;background:rgba(0,0,0,.7);color:#fff;font-size:16px}
#incM .row{display:flex;gap:10px;margin-top:10px}
#incM .row button{flex:1;padding:13px;border-radius:14px;border:0;font:700 15px system-ui;cursor:pointer;background:#2a3b49;color:#eef3f7}
#incM .row button.go{background:#b3261e;color:#fff}
#incM .row button.ok{background:#1f7a3f;color:#fff}
#incM .muted{color:#8fa3b3;font-size:13px}
#incM .err{color:#ff8a80;font-weight:600;margin:8px 0}
#incM .item{display:flex;gap:12px;align-items:center;padding:12px;border:1px solid #2a3b49;border-radius:14px;margin:8px 0;cursor:pointer;background:#0d1b26}
#incM .item .ic{font-size:26px}
#incM .item .tx{flex:1}
#incM .item small{color:#8fa3b3}
#incM .item.card{display:block}
#incM .item .hd{display:flex;gap:12px;align-items:center}
#incM .item .cm{margin-top:8px;font-size:14px}
#incM .item .ph{margin-top:8px}#incM .item .ph img{width:100%;max-height:260px;object-fit:cover;border-radius:10px;display:block}
#incM .warn{background:#3a2a10;border:1px solid #ffb02e;border-radius:12px;padding:10px;margin:10px 0;font-size:14px}
#incM .warn button{margin-top:8px;padding:9px 12px;border-radius:10px;border:0;background:#ffb02e;color:#141f29;font-weight:700}
.incMk{width:38px;height:38px;border-radius:50%;display:grid;place-items:center;font-size:20px;border:3px solid #fff;box-shadow:0 0 0 3px #b3261e,0 4px 12px rgba(0,0,0,.5);animation:incP 1.6s infinite}
@keyframes incP{0%,100%{box-shadow:0 0 0 3px #b3261e,0 0 0 0 rgba(179,38,30,.6)}50%{box-shadow:0 0 0 3px #b3261e,0 0 0 12px rgba(179,38,30,0)}}`;
  document.head.appendChild(css);
  const M = document.createElement('div'); M.id = 'incM'; M.innerHTML = '<div class="box" id="incBox"></div>';
  document.body.appendChild(M);
  M.addEventListener('click', e => { if(e.target === M) close(); });
  const close = () => M.classList.remove('open');
  const show = html => { $('incBox').innerHTML = html; M.classList.add('open'); };
  const prevClose = window.closeSheetIfOpen;
  window.closeSheetIfOpen = function(){ if(M.classList.contains('open')){ close(); return true; } return prevClose ? prevClose() : false; };

  // ---------- gyrophare rouge (WebGL) : animation au signalement ----------
  const BEACON_FS = `precision mediump float;
uniform vec2 R; uniform float T, A;
void main(){
  vec2 uv = (gl_FragCoord.xy - .5 * R) / R.y;
  float S = .11;                                  // taille du gyrophare
  vec2 c = vec2(0., .10);                         // centre de la lampe
  float a = T * 7.5;                              // rotation du miroir (~1,2 tour/s)
  vec2 p = uv - c;
  float r = length(p), ang = atan(p.y, p.x);
  float d1 = abs(mod(ang - a + 3.14159, 6.28318) - 3.14159);
  float d2 = abs(mod(ang - a, 6.28318) - 3.14159);
  float beam = exp(-d1 * d1 * 7.) + .8 * exp(-d2 * d2 * 7.);
  beam *= smoothstep(S * .9, S * 1.8, r) * (exp(-r * 1.4) + .25);
  float face = pow(max(0., cos(a)), 8.);          // faisceau face à nous : éclair
  vec3 col = vec3(.05, 0., 0.) + vec3(1., .09, .05) * beam * 1.4;
  col += vec3(1., .06, .03) * face * .55 * exp(-r * 1.2);
  float alpha = .78 + .2 * min(1., beam + face);
  // socle métal
  vec2 q = uv - (c + vec2(0., -S * 1.05));
  float base = step(abs(q.x), S * 1.25) * step(abs(q.y), S * .28);
  vec3 metal = mix(vec3(.10, .11, .13), vec3(.30, .32, .36), smoothstep(-S * .28, S * .28, q.y)) * (1. - .5 * pow(abs(q.x) / (S * 1.25), 6.));
  col = mix(col, metal, base); alpha = max(alpha, base);
  // dôme de verre rouge, lampe tournante à l'intérieur
  vec2 dq = (uv - (c + vec2(0., -S * .78))) / S;
  float dome = step(length(dq / vec2(1., 1.35)), 1.) * step(0., dq.y);
  float lampX = sin(a) * .55, lampI = .3 + .7 * max(0., cos(a));
  float lamp = exp(-length((dq - vec2(lampX, .55)) * vec2(1., 1.4)) * 3.2) * lampI;
  float shade = 1. - .55 * pow(length(dq / vec2(1., 1.35)), 3.);
  vec3 glass = vec3(.45, .01, .01) * shade + vec3(1., .45, .3) * lamp * 1.8;
  glass += vec3(.18, .01, .01) * step(.92, abs(sin(dq.x * 9.)));                       // stries du verre
  glass += vec3(1.) * .6 * exp(-length(dq - vec2(-.45, 1.)) * 9.);                    // reflet
  col = mix(col, glass, dome); alpha = max(alpha, dome);
  col += vec3(1., .12, .06) * lampI * .45 * exp(-length(uv - c) / S * 1.3) * (1. - dome) * (1. - base);
  gl_FragColor = vec4(col * A, alpha * A);
}`;
  function beacon(title, sub, ms){
    ms = ms || 3200;
    try { navigator.vibrate && navigator.vibrate([0, 300, 150, 300, 150, 500]); } catch(e){}
    const wrap = document.createElement('div');
    wrap.style.cssText = 'position:fixed;inset:0;z-index:4000';
    const cv = document.createElement('canvas'); cv.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';
    const tx = document.createElement('div');
    tx.style.cssText = 'position:absolute;left:16px;right:16px;top:58%;text-align:center;color:#fff;font:800 26px system-ui,sans-serif;letter-spacing:.06em;text-shadow:0 0 18px #ff2a1a,0 2px 4px #000';
    tx.innerHTML = esc(title) + (sub ? '<div style="font:600 16px system-ui;letter-spacing:0;margin-top:8px;opacity:.95">' + esc(sub) + '</div>' : '');
    wrap.appendChild(cv); wrap.appendChild(tx); document.body.appendChild(wrap);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    cv.width = innerWidth * dpr; cv.height = innerHeight * dpr;
    let gl = null; try { gl = cv.getContext('webgl', {premultipliedAlpha:true, alpha:true}); } catch(e){}
    let raf = 0, t0 = performance.now(), done = false;
    const end = () => { if(done) return; done = true; cancelAnimationFrame(raf); wrap.style.transition = 'opacity .35s'; wrap.style.opacity = '0'; setTimeout(() => wrap.remove(), 400); };
    wrap.onclick = end; setTimeout(end, ms);
    if(!gl){   // pas de WebGL : simple éclat rouge clignotant
      wrap.style.animation = 'incFl .5s infinite alternate';
      const st = document.createElement('style'); st.textContent = '@keyframes incFl{from{background:rgba(120,0,0,.2)}to{background:rgba(255,20,10,.55)}}'; wrap.appendChild(st);
      return;
    }
    const sh = (type, src) => { const o = gl.createShader(type); gl.shaderSource(o, src); gl.compileShader(o); return o; };
    const pr = gl.createProgram();
    gl.attachShader(pr, sh(gl.VERTEX_SHADER, 'attribute vec2 v;void main(){gl_Position=vec4(v,0.,1.);}'));
    gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, BEACON_FS));
    gl.linkProgram(pr);
    if(!gl.getProgramParameter(pr, gl.LINK_STATUS)){ wrap.style.background = 'rgba(200,0,0,.45)'; return; }
    gl.useProgram(pr);
    const bf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, bf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const lv = gl.getAttribLocation(pr, 'v'); gl.enableVertexAttribArray(lv); gl.vertexAttribPointer(lv, 2, gl.FLOAT, false, 0, 0);
    const uR = gl.getUniformLocation(pr, 'R'), uT = gl.getUniformLocation(pr, 'T'), uA = gl.getUniformLocation(pr, 'A');
    gl.viewport(0, 0, cv.width, cv.height);
    const frame = now => {
      const t = (now - t0) / 1000, k = t * 1000;
      const A = Math.min(1, t / .25) * Math.min(1, Math.max(0, (ms - k) / 400));
      gl.uniform2f(uR, cv.width, cv.height); gl.uniform1f(uT, t); gl.uniform1f(uA, A);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      if(!done) raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
  }

  // ---------- canal commun à tous les téléphones qui ont l'appli (pas de code d'équipe) ----------
  // Les messages restent chiffrés : illisibles pour qui n'a pas l'appli.
  const RAW = 'c+STyOMhQ7DUUmrg16Nt9CwA+w0NiE8MAIcsnHsYwyw=';
  let K = null;   // {topic, key}
  async function team(){
    if(K) return K;
    if(!(window.crypto && crypto.subtle)) return null;
    const rb = unb64(RAW);
    const topic = 'pnfr_' + hex(await crypto.subtle.digest('SHA-256', new Uint8Array([...rb, ...enc.encode('/canal')]))).slice(0, 32);
    const key = await crypto.subtle.importKey('raw', rb, 'AES-GCM', false, ['encrypt', 'decrypt']);
    K = {topic, key};
    if(window.PNInc) try { PNInc.configure(topic, RAW, dev()); } catch(e){}
    return K;
  }
  function dev(){ let d = ls.get('inc.dev'); if(!d){ d = Math.random().toString(36).slice(2, 12); ls.set('inc.dev', d); } return d; }

  async function seal(obj){
    const k = await team(); const iv = crypto.getRandomValues(new Uint8Array(12));
    const ct = await crypto.subtle.encrypt({name:'AES-GCM', iv}, k.key, enc.encode(JSON.stringify(obj)));
    return 'pnfr1:' + b64(iv) + '.' + b64(ct);
  }
  /** Photo : réduite (1280 px, JPEG), chiffrée (iv + données), déposée en pièce jointe sur le canal. */
  async function shrink(file){
    const url = URL.createObjectURL(file);
    try {
      const img = await new Promise((ok, ko) => { const i = new Image(); i.onload = () => ok(i); i.onerror = ko; i.src = url; });
      const k = Math.min(1, 1280 / Math.max(img.naturalWidth, img.naturalHeight));
      const cv = document.createElement('canvas'); cv.width = Math.round(img.naturalWidth * k); cv.height = Math.round(img.naturalHeight * k);
      cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
      return await new Promise(ok => cv.toBlob(b => ok(b), 'image/jpeg', .72));
    } finally { URL.revokeObjectURL(url); }
  }
  async function uploadPhoto(blob){
    const k = await team(), iv = crypto.getRandomValues(new Uint8Array(12));
    const ct = new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM', iv}, k.key, await blob.arrayBuffer()));
    const all = new Uint8Array(12 + ct.length); all.set(iv); all.set(ct, 12);
    const r = await fetch(NTFY + k.topic + '?filename=photo.bin&message=pnfr-photo', {method:'POST', body:new Blob([all])});
    if(!r.ok) throw new Error('photo refusée (' + r.status + ')');
    const j = await r.json();
    if(!j.attachment || !j.attachment.url) throw new Error('photo non enregistrée');
    return j.attachment.url;
  }
  const PH = {};
  async function photoURL(o){
    if(!o.ph) return null;
    if(PH[o.id]) return PH[o.id];
    let data = ls.get('inc.ph.' + o.id);
    if(!data){
      try {
        const r = await fetch(o.ph, {cache:'force-cache'}); if(!r.ok) return null;
        const all = new Uint8Array(await r.arrayBuffer()), k = await team();
        const pt = await crypto.subtle.decrypt({name:'AES-GCM', iv:all.slice(0, 12)}, k.key, all.slice(12));
        data = 'data:image/jpeg;base64,' + b64(pt);
        // on garde les photos des incidents (la copie en ligne disparaît au bout de quelques heures)
        try {
          const keys = Object.keys(localStorage).filter(x => x.indexOf('inc.ph.') === 0);
          while(keys.length >= 8) localStorage.removeItem(keys.shift());
          ls.set('inc.ph.' + o.id, data);
        } catch(e){}
      } catch(e){ return null; }
    }
    return PH[o.id] = data;
  }

  async function open_(body){
    try {
      if(!body || body.indexOf('pnfr1:') !== 0) return null;
      const [iv, ct] = body.slice(6).split('.'); const k = await team();
      return JSON.parse(dec.decode(await crypto.subtle.decrypt({name:'AES-GCM', iv:unb64(iv)}, k.key, unb64(ct))));
    } catch(e){ return null; }
  }

  // ---------- incidents connus (fusion : téléphone + canal) ----------
  let INC = {};
  try { INC = JSON.parse(ls.get('inc.list')) || {}; } catch(e){}
  function merge(o){
    if(!o || !o.id) return false;
    const cur = INC[o.id];
    if(cur){
      if(cur.st === 'closed') return false;                              // un incident levé le reste
      if(o.st !== 'closed' && (o.u || o.at) <= (cur.u || cur.at)) return false;
    }
    INC[o.id] = o; return true;
  }
  function save(){
    const now = Date.now();
    for(const id in INC) if(now - (INC[id].u || INC[id].at || 0) > 7 * 86400e3) delete INC[id];
    ls.set('inc.list', JSON.stringify(INC));
  }
  const active = () => Object.values(INC).filter(o => o.t !== 'meteo' && o.st !== 'closed' && Date.now() - o.at < SHOW_MS).sort((a, b) => b.at - a.at);

  let first = true;
  async function poll(){
    if(!(await team())) return;
    let changed = false, fresh = null;
    if(window.PNInc) try { for(const o of JSON.parse(PNInc.list() || '[]')) changed = merge(o) || changed; } catch(e){}
    try {
      const r = await fetch(NTFY + K.topic + '/json?poll=1&since=24h', {cache:'no-store'});
      if(r.ok) for(const line of (await r.text()).split('\n')){
        if(!line.trim()) continue;
        let m; try { m = JSON.parse(line); } catch(e){ continue; }
        if(m.event !== 'message') continue;
        const o = await open_(m.message);
        if(o){
          if(!o.at) o.at = m.time * 1000;
          const isNew = !INC[o.id] && o.t !== 'meteo' && o.st !== 'closed' && o.dev !== dev() && Date.now() - o.at < 10 * 60e3 && !first;
          if(merge(o)){ changed = true; if(isNew) fresh = o; }
        }
      }
    } catch(e){}
    first = false;
    if(changed){ save(); draw(); }
    if(fresh) beacon('⚠ INCIDENT', (TY[fresh.t] || {name:'Incident'}).name + ' — ' + where(fresh), 2600);
  }

  async function send(o){
    const body = await seal(o);
    const r = await fetch(NTFY + K.topic, {method:'POST', body});
    if(!r.ok) throw new Error('envoi refusé (' + r.status + ')');
    merge(o); save(); draw();
  }

  // ---------- carte ----------
  let layer = null;
  function draw(){
    if(typeof map === 'undefined' || !map || !window.L) return;
    if(!layer) layer = L.layerGroup().addTo(map);
    layer.clearLayers();
    const list = active();
    for(const o of list){
      const ty = TY[o.t] || {ico:'⚠', col:'#ff5a4e'};
      const icon = L.divIcon({className:'', iconSize:[38, 38], iconAnchor:[19, 19], html:'<div class="incMk" style="background:' + ty.col + '">' + ty.ico + '</div>'});
      L.marker([o.lat, o.lon], {icon, zIndexOffset:5000}).on('click', () => detail(o.id)).addTo(layer);
    }
    const b = $('incList'), n = $('incN');
    if(b){ b.classList.toggle('has', list.length > 0); n.textContent = list.length || ''; }
  }

  const ago = t => { const m = Math.round((Date.now() - t) / 60000); return m < 1 ? 'à l\'instant' : m < 60 ? 'il y a ' + m + ' min' : m < 1440 ? 'il y a ' + Math.floor(m / 60) + ' h ' + String(m % 60).padStart(2, '0') : new Date(t).toLocaleString('fr-FR', {weekday:'short', day:'numeric', hour:'2-digit', minute:'2-digit'}); };
  const where = o => ['Ligne ' + o.line, 'PK ' + o.pk, o.place].filter(x => x && !/undefined|—/.test(x)).join(' · ');

  function phoneWarn(){
    if(!window.PNInc) return '';
    let st = ''; try { st = PNInc.status(); } catch(e){ return ''; }
    let h = '';
    if(st.indexOf('nonotif') >= 0) h += '<div class="warn">Les notifications sont bloquées : tu ne seras pas prévenu des incidents.<br><button id="incNotif">Autoriser les notifications</button></div>';
    if(st.indexOf('nobatt') >= 0) h += '<div class="warn">Le téléphone peut couper la veille pour économiser la batterie (alertes en retard ou perdues).<br><button id="incBatt">Ne pas brider PN de France</button></div>';
    return h;
  }
  function bindWarn(){
    if($('incNotif')) $('incNotif').onclick = () => { try { PNInc.notifSettings(); } catch(e){} };
    if($('incBatt')) $('incBatt').onclick = () => { try { PNInc.battery(); } catch(e){} };
  }

  // ---------- signaler (depuis un PK pointé sur la carte) ----------
  async function report(p){
    if(!p || !p.pk || p.pk === '—'){ say('Touche d\'abord la voie à l\'endroit de l\'incident'); return; }
    if(!(await team())){ say('Signalement impossible sur ce téléphone'); return; }
    const pk = String(p.pk).replace(/^≈\s*/, '');
    const name = ls.get('inc.name') || '';
    let photo = null;
    show('<h3>⚠ Signaler un incident</h3><div class="where">Ligne ' + esc(p.ligne) + ' · PK ' + esc(pk) + (p.kind === 'pt' ? '' : ' · ' + esc(p.title)) + '</div>' +
      '<select id="incT"><option value="">— Choisir l\'incident —</option>' + TYPES.map(x => '<option value="' + x.t + '">' + x.ico + '  Incident ' + x.name + '</option>').join('') + '</select>' +
      '<textarea id="incC" placeholder="Remarques : voie 1 ou 2, gravité, circulation possible…"></textarea>' +
      '<label class="phbtn" id="incPhL">📷 Ajouter une photo<input type="file" id="incPh" accept="image/*"></label>' +
      '<div id="incPv"></div>' +
      '<input id="incName" placeholder="Ton nom (affiché aux autres)" value="' + esc(name) + '">' +
      '<div class="err" id="incErr"></div>' +
      '<div class="row"><button id="incX">Annuler</button><button id="incGo" class="go">Valider</button></div>' +
      '<p class="muted">Tous les téléphones qui ont l\'appli reçoivent une alerte avec la ligne et le PK.</p>');
    $('incT').onchange = () => { $('incErr').textContent = ''; };
    $('incPh').onchange = async e => {
      const f = e.target.files && e.target.files[0]; if(!f) return;
      $('incPv').innerHTML = '<p class="muted">Préparation de la photo…</p>';
      try {
        photo = await shrink(f);
        const u = URL.createObjectURL(photo);
        $('incPv').innerHTML = '<div class="pv"><img src="' + u + '"><button id="incPhX">✕</button></div>';
        $('incPhX').onclick = () => { photo = null; $('incPv').innerHTML = ''; $('incPh').value = ''; };
        $('incPhL').firstChild.textContent = '📷 Changer la photo';
      } catch(err){ photo = null; $('incPv').innerHTML = '<p class="err">Photo illisible.</p>'; }
    };
    $('incX').onclick = close;
    $('incGo').onclick = async () => {
      const sel = $('incT').value;
      if(!sel){ $('incErr').textContent = 'Choisis l\'incident dans la liste.'; return; }
      const by = $('incName').value.trim(); ls.set('inc.name', by || null);
      const now = Date.now();
      const o = {v:1, id:dev() + '-' + now.toString(36), t:sel, line:p.ligne, pk, lat:+p.lat, lon:+p.lon,
        place:p.kind === 'pt' ? (p.com || '') : (p.title || ''), c:$('incC').value.trim().slice(0, 500), by, dev:dev(), at:now, u:now, st:'open'};
      $('incGo').disabled = true;
      try {
        if(photo){ $('incGo').textContent = 'Envoi de la photo…'; o.ph = await uploadPhoto(photo); }
        $('incGo').textContent = 'Envoi…';
        await send(o);
        beacon('INCIDENT SIGNALÉ', (TY[sel] || {}).name + ' — ' + where(o));
        show('<h3>✅ Incident envoyé</h3><p>' + esc((TY[sel] || {}).name) + ' — ' + esc(where(o)) + '</p><p class="muted">Tous les téléphones sont prévenus.</p>' + phoneWarn() + '<div class="row"><button id="incX" class="ok">OK</button></div>');
        bindWarn(); $('incX').onclick = close;
      } catch(e){
        $('incGo').disabled = false; $('incGo').textContent = 'Valider';
        $('incErr').textContent = 'Pas envoyé : ' + (navigator.onLine === false ? 'pas de réseau.' : e.message) + ' Réessaie.';
      }
    };
  }

  // ---------- détail / liste ----------
  function detail(id){
    const o = INC[id]; if(!o) return;
    const ty = TY[o.t] || {ico:'⚠', name:'Incident'};
    show('<h3>' + ty.ico + ' ' + esc(ty.name) + (o.st === 'closed' ? ' — levé' : '') + '</h3><div class="where">' + esc(where(o)) + '</div>' +
      (o.c ? '<p>' + esc(o.c) + '</p>' : '') + (o.ph ? '<div id="incPhoto" class="muted">Chargement de la photo…</div>' : '') +
      '<p class="muted">Signalé ' + ago(o.at) + (o.by ? ' par ' + esc(o.by) : '') + (o.st === 'closed' ? '<br>Levé ' + ago(o.u) + (o.cb ? ' par ' + esc(o.cb) : '') : '') + '</p>' +
      '<div class="err" id="incErr"></div>' +
      '<div class="row"><button id="incGoMap">Voir sur la carte</button>' + (o.st !== 'closed' ? '<button id="incEnd" class="ok">Incident levé</button>' : '') + '</div>' +
      '<div class="row"><button id="incX">Fermer</button></div>');
    $('incX').onclick = close;
    if(o.ph) photoURL(o).then(u => { const el = $('incPhoto'); if(el) el.innerHTML = u ? '<img class="ph" src="' + u + '">' : 'Photo plus disponible (gardée quelques heures en ligne).'; });
    $('incGoMap').onclick = () => { close(); map.setView([o.lat, o.lon], Math.max(map.getZoom(), 16)); };
    if($('incEnd')) $('incEnd').onclick = async () => {
      if(!confirm('Confirmer : l\'incident est levé ? Toute l\'équipe sera prévenue.')) return;
      const by = ls.get('inc.name') || '';
      const c = Object.assign({}, o, {st:'closed', u:Date.now(), cb:by, dev:dev()});
      try { await send(c); close(); say('Incident levé : équipe prévenue'); }
      catch(e){ $('incErr').textContent = 'Pas envoyé : ' + e.message; }
    };
  }

  async function list(){
    await team();
    poll();
    const a = active();
    show('<h3>⚠ Incidents en cours</h3>' +
      (a.length ? a.map(o => { const ty = TY[o.t] || {ico:'⚠', name:'Incident'};
        return '<div class="item card" data-id="' + esc(o.id) + '"><div class="hd"><span class="ic">' + ty.ico + '</span><span class="tx"><b>' + esc(ty.name) + '</b><br>' + esc(where(o)) +
          '<br><small>' + ago(o.at) + (o.by ? ' · ' + esc(o.by) : '') + '</small></span>›</div>' +
          (o.c ? '<div class="cm">' + esc(o.c) + '</div>' : '') + (o.ph ? '<div class="ph" data-ph="' + esc(o.id) + '"><span class="muted">Chargement de la photo…</span></div>' : '') + '</div>'; }).join('')
        : '<p class="muted">Aucun incident en cours.</p>') +
      '<div class="row"><button id="incX">Fermer</button></div>');
    $('incX').onclick = close;
    $('incBox').querySelectorAll('.item').forEach(el => el.onclick = () => { const o = INC[el.dataset.id]; close(); map.setView([o.lat, o.lon], Math.max(map.getZoom(), 16)); setTimeout(() => detail(o.id), 400); });
    $('incBox').querySelectorAll('[data-ph]').forEach(el => { const o = INC[el.dataset.ph]; photoURL(o).then(u => { el.innerHTML = u ? '<img src="' + u + '">' : '<span class="muted">Photo plus disponible</span>'; }); });
  }

  function focus(id){
    if(String(id).indexOf('meteo-') === 0){ if(window.PNV){ PNV.load().then(() => PNV.open()); } return; }   // alerte vigilance météo
    poll().then(() => {
      const o = INC[id];
      if(o && o.st !== 'closed') beacon('⚠ INCIDENT', (TY[o.t] || {name:'Incident'}).name + ' — ' + where(o), 2600);
      if(o){ map.setView([o.lat, o.lon], Math.max(map.getZoom(), 16)); detail(id); }
      else list();
    });
  }

  window.PNI = {report, list, focus, poll, beacon};
  if($('incBtn')) $('incBtn').onclick = () => report(window.SHEET_P);
  if($('incList')) $('incList').onclick = list;
  draw();
  // démarrage : canal de l'équipe + veille Android, puis relève toutes les 30 s quand l'appli est ouverte
  setTimeout(async () => {
    try { await team(); } catch(e){}
    await poll();
    if(window.PNInc){ const p = PNInc.pending(); if(p) focus(p); }
  }, 1500);
  setInterval(() => { if(!document.hidden) poll(); }, 30000);
  document.addEventListener('visibilitychange', () => { if(!document.hidden) poll(); });
})();
