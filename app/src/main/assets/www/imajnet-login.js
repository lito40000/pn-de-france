// Connexion automatique à Imajnet, injectée par l'appli Android (ImajnetActivity) dans chaque page d'Imajnet.
// Mis à jour à distance comme les autres pages : on peut le corriger sans nouvelle APK.
// 1. Page d'accueil avec un bouton « Se connecter » : on le touche.
// 2. Formulaire de connexion : on remplit l'identifiant et le mot de passe et on valide.
// Au plus 2 envois du formulaire et 3 appuis sur « Se connecter » par tranche de 5 minutes, pour ne pas bloquer le compte.
(function(U, P){
  // Position du PN choisi : la géolocalisation d'Imajnet (bouton « ma position ») y emmène directement.
  var T = window.__pnTarget;
  if(T && isFinite(T.lat) && isFinite(T.lon) && navigator.geolocation && !navigator.geolocation.__pn){
    var pos = function(){ return {coords:{latitude:T.lat, longitude:T.lon, accuracy:5, altitude:null, altitudeAccuracy:null, heading:null, speed:null}, timestamp:Date.now()}; };
    var g = {__pn:1,
      getCurrentPosition:function(ok){ setTimeout(function(){ ok(pos()); }, 50); },
      watchPosition:function(ok){ setTimeout(function(){ ok(pos()); }, 50); return 1; },
      clearWatch:function(){}};
    try { Object.defineProperty(navigator, 'geolocation', {configurable:true, get:function(){ return g; }}); } catch(e){}
  }
  if(window.__pnLogin) return; window.__pnLogin = 1;
  var t0 = Date.now(), done = false;
  function vis(e){ if(!e || e.disabled) return false; var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; }
  function txt(e){ return ((e.textContent || '') + ' ' + (e.value || '') + ' ' + (e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('title') || '')).replace(/\s+/g, ' ').trim(); }
  function quota(k, max){
    try {
      var o = JSON.parse(localStorage.getItem('__pn_' + k) || '{}');
      if(!o.t || Date.now() - o.t > 5 * 60 * 1000) o = {t:Date.now(), n:0};
      if(o.n >= max) return false;
      o.n++; localStorage.setItem('__pn_' + k, JSON.stringify(o)); return true;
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
    if(!quota('submit', 2)) return;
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
    if(btn && quota('enter', 3)){ done = true; btn.removeAttribute('target'); btn.click(); setTimeout(function(){ done = false; window.__pnLogin = 1; tick(); }, 1500); return; }
    setTimeout(tick, 500);
  }
  if(U && P) tick();
})
