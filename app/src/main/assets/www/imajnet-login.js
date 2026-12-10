// Connexion automatique à Imajnet, injectée par l'appli Android (ImajnetActivity) dans chaque page d'Imajnet.
// Mis à jour à distance comme les autres pages : on peut le corriger sans nouvelle APK.
// 1. Page d'accueil avec un bouton « Se connecter » : on le touche.
// 2. Formulaire de connexion : on remplit l'identifiant et le mot de passe et on valide.
// Au plus 3 envois du formulaire et 6 appuis sur « Se connecter » à chaque ouverture d'Imajnet, pour ne pas bloquer le compte.
(function(U, P){
  // Connexion réussie (on est dans l'application Imajnet) : on remet les compteurs de sécurité à zéro.
  function resetQuota(){ try { sessionStorage.removeItem('__pn_enter'); sessionStorage.removeItem('__pn_submit'); } catch(e){} }
  // Position du PN choisi : la géolocalisation d'Imajnet (bouton « ma position ») y emmène directement.
  var T = window.__pnTarget;
  // (Installé même sans point, page préchargée : sans point visé, on laisse passer la vraie position.)
  if(navigator.geolocation && !navigator.geolocation.__pn){
    var orig = navigator.geolocation;
    var has = function(){ var X = window.__pnTarget; return X && isFinite(X.lat) && isFinite(X.lon); };
    var pos = function(){ var X = window.__pnTarget; return {coords:{latitude:X.lat, longitude:X.lon, accuracy:5, altitude:null, altitudeAccuracy:null, heading:null, speed:null}, timestamp:Date.now()}; };
    var g = {__pn:1,
      getCurrentPosition:function(ok, err, opt){ if(!has()) return orig.getCurrentPosition(ok, err, opt); window.__pnGeoAt = Date.now(); resetQuota(); setTimeout(function(){ ok(pos()); }, 50); },
      watchPosition:function(ok, err, opt){ (window.__pnWatch = window.__pnWatch || []).push(ok); if(!has()) return orig.watchPosition(ok, err, opt); window.__pnGeoAt = Date.now(); resetQuota(); setTimeout(function(){ ok(pos()); }, 50); return 1; },
      clearWatch:function(id){ try { orig.clearWatch(id); } catch(e){} }};
    try { Object.defineProperty(navigator, 'geolocation', {configurable:true, get:function(){ return g; }}); } catch(e){}
  }
  if(window.__pnLogin) return; window.__pnLogin = 1;
  var t0 = Date.now(), done = false;
  function vis(e){ if(!e || e.disabled) return false; var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; }
  function txt(e){ return ((e.textContent || '') + ' ' + (e.value || '') + ' ' + (e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('title') || '')).replace(/\s+/g, ' ').trim(); }
  function quota(k, max){
    try {
      var o = JSON.parse(sessionStorage.getItem('__pn_' + k) || '{}');
      if(!o.t || Date.now() - o.t > 5 * 60 * 1000) o = {t:Date.now(), n:0};
      if(o.n >= max) return false;
      o.n++; sessionStorage.setItem('__pn_' + k, JSON.stringify(o)); return true;
    } catch(e){ return true; }
  }
  function set(e, v){
    var d = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
    e.focus(); d.set.call(e, v);
    ['input', 'change', 'keyup', 'blur'].forEach(function(t){ e.dispatchEvent(new Event(t, {bubbles:true})); });
  }
  function form(pw){
    var root = pw.form || pw.closest('form,[role=dialog],.modal,.login,div') || document;
    var ins = [].filter.call((pw.form || document).querySelectorAll('input'), function(e){ return vis(e) && e !== pw && /^(text|email|tel|)$/i.test(e.getAttribute('type') || ''); });
    var us = null;
    ins.forEach(function(e){ if(e.compareDocumentPosition(pw) & Node.DOCUMENT_POSITION_FOLLOWING) us = e; });
    us = us || ins[0];
    if(us && !us.value) set(us, U);
    if(!pw.value) set(pw, P);
    if(!quota('submit', 3)) return;
    setTimeout(function(){
      var scope = pw.form || document;
      var b = [].filter.call(scope.querySelectorAll('button,input[type=submit],[role=button],a'), vis);
      var s = b.filter(function(x){ return /connex|connect|login|log in|sign in|valider|entrer|^ok$/i.test(txt(x)); })[0]
           || b.filter(function(x){ return (x.getAttribute('type') || '').toLowerCase() === 'submit'; })[0];
      if(s) s.click();
      else if(pw.form){ pw.form.requestSubmit ? pw.form.requestSubmit() : pw.form.submit(); }
      else pw.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', keyCode:13, bubbles:true}));
    }, 400);
  }
  function tick(){
    if(done || Date.now() - t0 > 25000) return;
    var pw = [].filter.call(document.querySelectorAll('input[type=password]'), vis)[0];
    if(pw){ done = true; form(pw); return; }
    var btn = [].filter.call(document.querySelectorAll('a,button,[role=button]'), function(e){
      return vis(e) && /^(se connecter|connexion|me connecter|login|log in|sign in|accéder|acceder)( à imajnet)?$/i.test(txt(e));
    })[0];
    if(btn && quota('enter', 6)){ done = true; btn.removeAttribute('target'); btn.click(); setTimeout(function(){ done = false; window.__pnLogin = 1; tick(); }, 1500); return; }
    setTimeout(tick, 500);
  }
  if(U && P) tick();

  // Vitesse proportionnelle à l'appui (avance et recul), au rythme où Imajnet charge les photos :
  // - chaque photo demandée attend qu'Imajnet ait changé de PK (sinon on réessaie : plus de « loupés ») ;
  // - appuis rapprochés : chaque appui demande plus de photos (plus tu tapes vite, plus ça va vite) ;
  // - appui long : pleine vitesse, aussi vite qu'Imajnet affiche les photos, jusqu'au relâchement.
  var HOLD = {longAfter:250, gap:20, wait:900, retries:2, tapWindow:900, maxPerTap:8, fastStart:90, fastMin:25, fastAccel:0.75, stallMs:1200, stallSlow:1.5, trial:1200};
  var Q = {dir:0, left:0, held:false, busy:false};
  var holdT = null, taps = [];
  var pkText = function(){
    var all = document.querySelectorAll('div,span,b,strong,p');
    for(var i = 0; i < all.length; i++){
      var e = all[i]; if(e.children.length) continue;
      var t = (e.textContent || '').trim();
      if(/^\d{1,4}\+\d{3}$/.test(t) && vis(e)) return t;
    }
    return null;
  };
  var pump = function(){
    if(Q.busy || !Q.dir || (Q.left <= 0 && !Q.held)) return;
    Q.busy = true;
    var dir = Q.dir, before = pkText(), tries = 0, t0;
    var send = function(){
      t0 = Date.now(); window.__pnStep(dir);
      var check = function(){
        if(Q.dir !== dir){ Q.busy = false; pump(); return; }
        var now = pkText();
        if(before === null ? Date.now() - t0 > 250 : now !== before){ Q.busy = false; if(!Q.held) Q.left--; setTimeout(pump, HOLD.gap); return; }
        if(Date.now() - t0 > HOLD.wait){ if(tries++ < HOLD.retries){ send(); return; } Q.busy = false; if(!Q.held) Q.left--; setTimeout(pump, HOLD.gap); return; }
        setTimeout(check, 40);
      };
      setTimeout(check, 40);
    };
    send();
  };
  window.__pnHold = function(dir){
    clearTimeout(holdT);
    if(!dir){ Q.held = false; if(Q.release){ Q.release(); Q.release = null; } return; }
    if(Q.dir !== dir){ Q.dir = dir; Q.left = 0; taps = []; }
    var now = Date.now();
    if(taps.length && now - taps[taps.length - 1] > HOLD.tapWindow) taps = [];
    taps.push(now); if(taps.length > 4) taps.shift();
    var n = 1;
    if(taps.length >= 2){ var span = (taps[taps.length - 1] - taps[0]) / (taps.length - 1); n = Math.max(1, Math.min(HOLD.maxPerTap, Math.round(800 / Math.max(span, 80)))); }
    Q.left += n;
    pump();
    // Appui long : deux façons d'aller vite, l'appli garde la plus rapide (mesurée au premier appui long, puis retenue) :
    //  - « doigt posé » sur la flèche d'Imajnet (sa vitesse d'appui maintenu) ;
    //  - « rafale » d'appuis très rapprochés (Imajnet saute les photos intermédiaires).
    holdT = setTimeout(function(){
      Q.held = true; Q.left = 0;
      var mode = null; try { mode = localStorage.getItem('__pn_holdMode2'); } catch(e){}
      var L = window.__pnLearned();
      // Mode retenu (le plus rapide mesuré) : utilisé tout de suite, en avant comme en arrière.
      if(mode === 'native' && window.__pnArrow(dir)){ native(L); return; }
      if(mode === 'rafale' || !window.__pnArrow(dir)) { rafale(); return; }
      if(mode === 'native'){ native(); return; }
      // Premier appui long : on essaie les deux et on compare le nombre de PK passés.
      var c1 = counter(); native(L);
      holdT = setTimeout(function(){
        if(!Q.held) { c1.stop(); return; }
        var nNative = c1.stop(); stopNative();
        var c2 = counter(); rafale();
        setTimeout(function(){
          var nRafale = c2.stop();
          var best = nRafale > nNative * 1.15 ? 'rafale' : 'native';
          if(nNative + nRafale > 2){ try { localStorage.setItem('__pn_holdMode2', best); } catch(e){} }
          if(best === 'native' && Q.held && Q.dir === dir){ clearTimeout(holdT); native(L); }
        }, HOLD.trial);
      }, HOLD.trial);
    }, HOLD.longAfter);
    function counter(){
      var n = 0, last = pkText(), on = true;
      var tick = function(){ if(!on) return; var p = pkText(); if(p !== last){ n++; last = p; } setTimeout(tick, 25); };
      tick();
      return {stop:function(){ on = false; return n; }};
    }
    function native(L){
      var arrow = window.__pnArrow(dir); if(!arrow){ rafale(); return; }
      window.__pnFinger(arrow, 'down', L);
      Q.release = function(){ window.__pnFinger(arrow, 'up', L); };
    }
    function stopNative(){ if(Q.release){ Q.release(); Q.release = null; } }
    function rafale(target){
      var d = target || HOLD.fastStart, lastPk = pkText(), lastMove = Date.now(), floor = target || HOLD.fastMin;
      var fire = function(){
        if(!Q.held || Q.dir !== dir) return;
        window.__pnStep(dir);
        var pk = pkText();
        if(pk !== lastPk){ lastPk = pk; lastMove = Date.now(); d = Math.max(HOLD.fastMin, d * HOLD.fastAccel); }
        else if(Date.now() - lastMove > HOLD.stallMs){ d = Math.min(300, d * HOLD.stallSlow); lastMove = Date.now(); }
        holdT = setTimeout(fire, d);
      };
      fire();
    }
  };
  // Boutons de volume (appli Android) : +1 avance d'une photo, -1 recule.
  // On touche les flèches rondes ↑ / ↓ en bas à gauche de la photo ; sinon flèches du clavier.
  // Flèche ↑ (dir > 0) ou ↓ (dir < 0) en bas à gauche de la photo.
  // (mémorisée 3 s : chercher la flèche dans toute la page à chaque photo ralentissait le défilement)
  var arrowCache = {};
  window.__pnArrow = function(dir){
    var ck = arrowCache[dir > 0 ? 1 : -1];
    if(ck && ck.e.isConnected && Date.now() - ck.t < 3000) return ck.e;
    var e = findArrow(dir);
    arrowCache[dir > 0 ? 1 : -1] = e ? {e:e, t:Date.now()} : null;
    return e;
  };
  function findArrow(dir){
    var W = innerWidth, H = innerHeight, c = [];
    var all = document.querySelectorAll('button,a,[role=button],div,span');
    for(var i = 0; i < all.length; i++){
      var e = all[i]; if(!vis(e)) continue;
      var r = e.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      if(r.width < 24 || r.width > 80 || Math.abs(r.width - r.height) > 8) continue;
      if(cx > W * 0.13 || cy < H * 0.55) continue;
      if(c.some(function(x){ return x.contains(e) || e.contains(x) || Math.abs(x.getBoundingClientRect().top - r.top) < 6; })) continue;   // un seul élément par bouton
      c.push(e);
    }
    c.sort(function(a, b){ return a.getBoundingClientRect().top - b.getBoundingClientRect().top; });
    return c.length >= 2 ? (dir > 0 ? c[0] : c[1]) : null;
  }
  // Envoie un appui (down / up) au plus profond élément sous le centre de la flèche, comme un vrai doigt.
  var fingerOn = null;
  var byPath = function(b, path){ var n = b; (path || []).forEach(function(i){ if(n && n.children[i]) n = n.children[i]; }); return n; };
  window.__pnFinger = function(b, phase, L){
    var r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    var t = phase === 'down' ? ((L && L.path ? byPath(b, L.path) : null) || document.elementFromPoint(x, y) || b) : (fingerOn || b);
    if(!b.contains(t) && !t.contains(b)) t = b;
    fingerOn = phase === 'down' ? t : null;
    var o = {bubbles:true, cancelable:true, composed:true, clientX:x, clientY:y, screenX:x, screenY:y, pointerId:1, pointerType:'touch', isPrimary:true, button:0, buttons:phase === 'down' ? 1 : 0};
    var types = phase === 'down' ? ((L && L.down) || ['pointerdown', 'touchstart', 'mousedown']) : ((L && L.up) || ['pointerup', 'touchend', 'mouseup']);
    types.forEach(function(ty){
      try {
        if(/^pointer/.test(ty) && window.PointerEvent) t.dispatchEvent(new PointerEvent(ty, o));
        else if(/^touch/.test(ty) && window.Touch && window.TouchEvent){
          var tc = new Touch({identifier:1, target:t, clientX:x, clientY:y, screenX:x, screenY:y, pageX:x + scrollX, pageY:y + scrollY});
          t.dispatchEvent(new TouchEvent(ty, {bubbles:true, cancelable:true, composed:true, touches:phase === 'down' ? [tc] : [], targetTouches:phase === 'down' ? [tc] : [], changedTouches:[tc]}));
        }
        else if(/^mouse/.test(ty)) t.dispatchEvent(new MouseEvent(ty, o));
      } catch(e){}
    });
    return t;
  };
  // Apprentissage : quand l'agent garde SON doigt sur la flèche ↑ ou ↓ d'Imajnet, on note les gestes reçus
  // et la vitesse obtenue (PK par seconde). Les boutons de volume reproduisent ensuite exactement ce geste.
  var lrn = null;
  var pathTo = function(b, t){ var p = []; while(t && t !== b && t.parentElement){ p.unshift([].indexOf.call(t.parentElement.children, t)); t = t.parentElement; } return t === b ? p : null; };
  ['pointerdown', 'touchstart', 'mousedown'].forEach(function(ty){
    addEventListener(ty, function(ev){
      if(!ev.isTrusted) return;
      var d = 0, a;
      if((a = window.__pnArrow(1)) && a.contains(ev.target)) d = 1;
      else if((a = window.__pnArrow(-1)) && a.contains(ev.target)) d = -1;
      if(!d) return;
      if(!lrn || !lrn.on){
        lrn = {d:d, t0:Date.now(), down:[], up:[], n:0, last:pkText(), on:true, path:pathTo(a, ev.target)};
        var tick = function(){ if(!lrn || !lrn.on) return; var p = pkText(); if(p !== lrn.last){ lrn.n++; lrn.last = p; } setTimeout(tick, 25); };
        tick();
      }
      if(lrn.down.indexOf(ty) < 0) lrn.down.push(ty);
    }, true);
  });
  ['pointerup', 'touchend', 'mouseup', 'pointercancel', 'touchcancel'].forEach(function(ty){
    addEventListener(ty, function(ev){
      if(!ev.isTrusted || !lrn) return;
      if(/cancel/.test(ty)){ lrn.on = false; return; }
      if(lrn.up.indexOf(ty) < 0) lrn.up.push(ty);
      if(!lrn.on) return;
      setTimeout(function(){
        if(!lrn || !lrn.on) return;
        lrn.on = false;
        var dur = (Date.now() - lrn.t0) / 1000;
        if(dur > 1 && lrn.n >= 3){
          var L = {rate:lrn.n / dur, down:lrn.down, up:lrn.up, path:lrn.path, at:Date.now()};
          try { localStorage.setItem('__pn_holdLearn', JSON.stringify(L)); localStorage.removeItem('__pn_holdMode2'); } catch(e){}
          toast('Vitesse retenue : ' + L.rate.toFixed(1) + ' photos/s. Volume maintenu = pareil.');
        }
      }, 60);
    }, true);
  });
  var toast = function(m){
    var d = document.createElement('div'); d.textContent = m;
    d.style.cssText = 'position:fixed;left:12px;right:12px;top:70px;z-index:2147483647;padding:12px 14px;border-radius:12px;background:#141f29f0;color:#fff;font:600 14px system-ui,sans-serif;text-align:center';
    document.body.appendChild(d); setTimeout(function(){ d.remove(); }, 3500);
  };
  // Pour l'appli Android : position (en pixels écran de la page) du centre de la flèche ↑ / ↓,
  // où elle pose un vrai doigt quand on appuie sur le volume. Mettre window.__pnVolTouch = false pour revenir à l'ancienne méthode.
  window.__pnArrowXY = function(dir, cssOk){
    if(window.__pnVolTouch === false) return '';
    var b = window.__pnArrow(dir); if(!b) return '';
    var r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    // Point rouge un instant à l'endroit touché (pour vérifier que le doigt tombe bien sur la flèche).
    try {
      var d = document.createElement('div');
      d.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;background:#ff2d2d;box-shadow:0 0 0 3px #fff;left:' + x + 'px;top:' + y + 'px';
      document.body.appendChild(d); setTimeout(function(){ d.remove(); }, 400);
    } catch(e){}
    // Nouvelle appli : px CSS + taille de la page (l'appli convertit) ; ancienne : px écran estimés.
    if(cssOk) return Math.round(x) + ',' + Math.round(y) + ',' + innerWidth + ',' + innerHeight;
    var k = window.devicePixelRatio || 1;
    return Math.round(x * k) + ',' + Math.round(y * k);
  };
  // Réglage de l'avance rapide (double appui maintenu) : vrais touchers toutes les N ms, ou 'hold' (doigt posé).
  window.__pnFastMode = function(){ return 'taps:40'; };
  // Bandeau pendant l'avance rapide (double appui sur le volume).
  window.__pnCruise = function(dir){
    var b = document.getElementById('__pnCruise');
    if(!dir){ if(b) b.remove(); return; }
    if(!b){ b = document.createElement('div'); b.id = '__pnCruise'; document.body.appendChild(b); }
    b.style.cssText = 'position:fixed;left:50%;top:64px;transform:translateX(-50%);z-index:2147483647;padding:10px 16px;border-radius:14px;background:#7a3fb8;color:#fff;font:700 15px system-ui,sans-serif;box-shadow:0 4px 14px rgba(0,0,0,.45);white-space:nowrap';
    b.textContent = (dir > 0 ? '⏩ Avance rapide' : '⏪ Recul rapide') + ' · lâche pour arrêter';
  };
  window.__pnLearned = function(){ try { return JSON.parse(localStorage.getItem('__pn_holdLearn')); } catch(e){ return null; } };
  window.__pnStep = function(dir){
    var b = window.__pnArrow(dir);
    if(b){ window.__pnFinger(b, 'down'); var t = window.__pnFinger(b, 'up'); try { t.click(); } catch(e){ b.click(); } return; }
    var k = dir > 0 ? 'ArrowUp' : 'ArrowDown', kc = dir > 0 ? 38 : 40;
    [document.activeElement || document.body, document].forEach(function(t){
      ['keydown', 'keyup'].forEach(function(ty){ try { t.dispatchEvent(new KeyboardEvent(ty, {key:k, code:k, keyCode:kc, which:kc, bubbles:true})); } catch(e){} });
    });
  };

  // Appui automatique sur le bouton de géolocalisation d'Imajnet : la vue part directement sur le point choisi.
  if(!window.__pnLocate){
    window.__pnLocate = 1;
    var t1 = Date.now();
    var GEO = /geoloc|locate\b|locate-|locatebtn|my-?pos|mylocation|my-location|gps|crosshair|center-?me|recenter|ma position|localiser|me localiser/i;
    var desc = function(e){ return [e.id, e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className, e.getAttribute('title'), e.getAttribute('aria-label'), e.getAttribute('data-tooltip'), e.getAttribute('mattooltip')].join(' '); };
    var findGeo = function(){
      var all = document.querySelectorAll('button,a,[role=button],div,span,i,mat-icon,svg,img');
      for(var i = 0; i < all.length; i++){
        var e = all[i]; if(!vis(e)) continue;
        var r = e.getBoundingClientRect(); if(r.width > 90 || r.height > 90) continue;
        var s = desc(e) + ' ' + (e.tagName === 'MAT-ICON' || e.tagName === 'I' ? e.textContent : '') + ' ' + (e.getAttribute('src') || '');
        if(GEO.test(s) || /my_location|gps_fixed|location_searching/.test(e.textContent || '')){
          return e.closest('button,a,[role=button]') || e;
        }
      }
      return null;
    };
    // Apprentissage : la première fois, l'agent touche lui-même le bouton de géolocalisation d'Imajnet ;
    // on retient ce bouton (il a déclenché la géolocalisation) pour appuyer dessus tout seul les fois suivantes.
    var KEY = '__pn_geoSel';
    var selOf = function(e){
      var parts = [];
      for(var n = e, k = 0; n && n.nodeType === 1 && n !== document.body && k < 6; n = n.parentElement, k++){
        var cls = (typeof n.className === 'string' ? n.className : (n.className && n.className.baseVal) || '').trim().split(/\s+/)
          .filter(function(c){ return c && !/^(ng-|cdk-|mat-focus|active|hover|focus|selected|is-|ripple)/.test(c) && !/\d{3,}/.test(c); }).slice(0, 3);
        var part = n.tagName.toLowerCase() + (n.id && !/\d{3,}/.test(n.id) ? '#' + n.id : '') + cls.map(function(c){ return '.' + CSS.escape(c); }).join('');
        parts.unshift(part); if(n.id && !/\d{3,}/.test(n.id)) break;
      }
      return parts.join(' > ');
    };
    var learned = function(){ try { var q = localStorage.getItem(KEY); var e = q && document.querySelector(q); return e && vis(e) ? e : null; } catch(err){ return null; } };
    var auto = false;
    document.addEventListener('click', function(ev){
      if(!ev.isTrusted) return;
      var el = ev.target.closest('button,a,[role=button]') || ev.target, t = Date.now();
      setTimeout(function(){ if((window.__pnGeoAt || 0) >= t){ try { localStorage.setItem(KEY, selOf(el)); } catch(err){} } }, 1500);
    }, true);
    // Bouton rond en bas à droite de la carte (moitié haute de l'écran) : c'est la géolocalisation d'Imajnet.
    var byPlace = function(){
      var W = innerWidth, H = innerHeight, best = null;
      var all = document.querySelectorAll('button,a,[role=button],div,span');
      for(var i = 0; i < all.length; i++){
        var e = all[i]; if(!vis(e)) continue;
        var r = e.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
        if(r.width < 24 || r.width > 80 || Math.abs(r.width - r.height) > 8) continue;      // rond / carré, taille d'un bouton
        if(cx < W - 140 || cy > H * 0.75 || cy < H * 0.15) continue;                       // coin droit, partie carte
        if(!e.querySelector('svg,img,i,mat-icon,span') && !/[-]/.test(e.textContent || '')) continue;  // contient une icône
        var br = parseFloat(getComputedStyle(e).borderRadius) || 0;
        var score = cy + (br >= r.width / 3 ? 200 : 0) + (e.tagName === 'BUTTON' ? 50 : 0);
        if(!best || score > best.s) best = {e:e, s:score};
      }
      return best && best.e;
    };
    var press = function(b){
      var r = b.getBoundingClientRect(), o = {bubbles:true, cancelable:true, clientX:r.left + r.width / 2, clientY:r.top + r.height / 2, pointerId:1, pointerType:'touch', isPrimary:true};
      ['pointerdown', 'mousedown', 'pointerup', 'mouseup'].forEach(function(t){ try { b.dispatchEvent(/^pointer/.test(t) && window.PointerEvent ? new PointerEvent(t, o) : new MouseEvent(t, o)); } catch(e){} });
      b.click();
    };
    var tries = 0, bad = [];
    var locate = function(){
      if(Date.now() - t1 > 60000 || (window.__pnGeoAt || 0) > t1) return;          // fini, ou déjà localisé
      if(document.querySelector('input[type=password]')){ setTimeout(locate, 1000); return; }
      var b = [learned(), findGeo(), byPlace()].filter(function(x){ return x && bad.indexOf(x) < 0; })[0];
      if(!b || tries >= 6){ if(tries < 6) setTimeout(locate, 700); return; }
      tries++; auto = true;
      setTimeout(function(){
        if((window.__pnGeoAt || 0) > t1) return;
        press(b);
        setTimeout(function(){ if((window.__pnGeoAt || 0) <= t1) bad.push(b); locate(); }, 2500);   // pas de géolocalisation : mauvais bouton
      }, tries === 1 ? 900 : 300);
    };
    if(T) setTimeout(locate, 300);

    // Écran de chargement pendant l'appui automatique, puis la photo des rails en plein écran.
    var ov = null;
    var showOv = function(){
      if(ov || !document.body) return;
      ov = document.createElement('div'); ov.id = '__pnWait';
      ov.style.cssText = 'position:fixed;inset:0;z-index:2147483646;background:#0d1b26;color:#eef3f7;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;font:600 17px system-ui,sans-serif;text-align:center;padding:24px';
      ov.innerHTML = '<div style="width:42px;height:42px;border-radius:50%;border:4px solid #2a3b49;border-top-color:#b07ae0;animation:__pnSpin 1s linear infinite"></div>'
        + '<div>Imajnet : on t\'emmène au point choisi…</div>'
        + '<div style="margin-top:10px;padding:14px 16px;border-radius:14px;background:#2a1f36;border:1px solid #b07ae0;max-width:340px;font-size:16px;line-height:1.4">⏩ <b>Double appui</b> sur <b>volume +</b> ou <b>volume −</b>,<br>et <b>garde le 2e appui</b> : avance (ou recul) <b>rapide</b>.<br><span style="font-weight:400;font-size:14px;color:#cdb8e8">Lâche pour t\'arrêter. Un appui simple : une photo.</span></div>'
        + '<div style="font-weight:400;font-size:13px;color:#8fa3b3">Touche l\'écran pour afficher Imajnet tout de suite</div>'
        + '<style>@keyframes __pnSpin{to{transform:rotate(360deg)}}</style>';
      ov.onclick = hideOv;
      document.body.appendChild(ov);
    };
    var hideOv = function(){ if(ov){ ov.remove(); ov = null; } setTimeout(tryBig, 300); };
    var photoPane = function(){
      var W = innerWidth, H = innerHeight, best = null;
      var all = document.body.getElementsByTagName('*');
      for(var i = 0; i < all.length; i++){
        var e = all[i], r = e.getBoundingClientRect();
        if(r.width < W * 0.95 || r.top < H * 0.25 || r.top > H * 0.75 || r.bottom < H * 0.9) continue;
        if(e.id === '__pnWait' || !vis(e)) continue;
        if(!best || r.height * r.width > best.a + 1) best = {e:e, a:r.height * r.width};
      }
      if(best) return best.e;
      // Sinon : la plus grande image / vidéo / zone de dessin de la moitié basse, puis son parent pleine largeur.
      var m = null;
      [].forEach.call(document.querySelectorAll('canvas,img,video'), function(e){
        var r = e.getBoundingClientRect(); if(!vis(e) || r.top < H * 0.25 || r.width < W * 0.6) return;
        if(!m || r.width * r.height > m.a) m = {e:e, a:r.width * r.height};
      });
      if(!m) return null;
      var n = m.e;
      while(n.parentElement && n.parentElement !== document.body){
        var pr = n.parentElement.getBoundingClientRect();
        if(pr.top < H * 0.25) break;
        n = n.parentElement;
      }
      return n;
    };
    var big = false;
    var expand = function(){
      var p = photoPane(); if(!p) return false;
      big = true;
      p.setAttribute('data-pn-big', '1');
      var st = document.getElementById('__pnBigCss') || document.createElement('style'); st.id = '__pnBigCss';
      st.textContent = '[data-pn-big]{position:fixed!important;left:0!important;top:0!important;right:0!important;bottom:0!important;width:100vw!important;height:100vh!important;max-height:none!important;z-index:2147483000!important;transform:none!important}';
      document.head.appendChild(st);
      if(document.getElementById('__pnMapBtn')){ st.disabled = false; document.getElementById('__pnMapBtn').textContent = '🗺️ Carte'; return true; }
      var b = document.createElement('button'); b.id = '__pnMapBtn'; b.textContent = '🗺️ Carte';
      b.style.cssText = 'position:fixed;right:12px;top:12px;z-index:2147483600;padding:9px 13px;border-radius:12px;border:0;background:#141f29e6;color:#fff;font:700 14px system-ui,sans-serif;box-shadow:0 3px 10px rgba(0,0,0,.4)';
      b.onclick = function(){ big = !big; bigWanted = big; st.disabled = !big; b.textContent = big ? '🗺️ Carte' : '📷 Plein écran'; for(var k = 1; k < 4; k++) setTimeout(function(){ dispatchEvent(new Event('resize')); }, k * 150); };
      document.body.appendChild(b);
      for(var k = 1; k < 6; k++) setTimeout(function(){ dispatchEvent(new Event('resize')); }, k * 200);
      return true;
    };
    // Plein écran de la photo : remis tout seul si Imajnet redessine sa page (sauf si on a choisi « Carte »).
    var bigWanted = true;
    var tryBig = function(){
      if(!bigWanted || ov || !window.__pnGeoAt) return;
      if(document.querySelector('input[type=password]')) return;
      var st = document.getElementById('__pnBigCss'), on = document.querySelector('[data-pn-big]');
      if(on && st && !st.disabled && on.getBoundingClientRect().top < 5) return;   // déjà en grand
      if(on) on.removeAttribute('data-pn-big');
      if(st) st.disabled = true;                                                  // on remesure la zone photo en vue normale
      if(!expand() && st && on){ on.setAttribute('data-pn-big', '1'); st.disabled = false; }
    };
    setInterval(tryBig, 1500);
    var finish = function(){
      if(Date.now() - t1 > 40000){ hideOv(); return; }
      var stuck = document.querySelector('input[type=password]') || [].some.call(document.querySelectorAll('a,button'), function(e){ return vis(e) && /^se connecter$/i.test((e.textContent || '').trim()); });
      if(stuck && Date.now() - t1 > 20000){ hideOv(); return; }   // connexion automatique impossible : on montre la page
      if((window.__pnGeoAt || 0) > t1){
        try { if(window.PNImajNative) PNImajNative.ready(location.href); } catch(e){}   // l'appli retient cette page pour la prochaine fois
        setTimeout(function(){ expand(); setTimeout(hideOv, 400); }, 700); return;
      }
      setTimeout(finish, 400);
    };
    // Réouverture d'Imajnet déjà chargé (l'appli garde la page) : on va juste au nouveau point.
    window.__pnRelocate = function(){
      t1 = Date.now(); tries = 0; bad = []; window.__pnGeoAt = 0;
      showOv();
      var w = window.__pnWatch || [];
      if(w.length){ window.__pnGeoAt = t1 + 1; var X = window.__pnTarget; w.forEach(function(f){ try { f({coords:{latitude:X.lat, longitude:X.lon, accuracy:5, altitude:null, altitudeAccuracy:null, heading:null, speed:null}, timestamp:Date.now()}); } catch(e){} }); }   // Imajnet suit la « position » : on la déplace
      else locate();
      finish();
    };
    var waitBody = function(){ if(document.body){ showOv(); finish(); } else setTimeout(waitBody, 100); };
    if(T) waitBody();
  }
})
