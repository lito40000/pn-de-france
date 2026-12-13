// Nouvelle version de l'appli (APK) : proposée directement dans l'appli, sans s'envoyer de fichier.
// Le dépôt public pn-de-france-web/apk.json indique la version minimale à avoir ({"version":127,"note":"…"}).
// Appli récente : téléchargement + installation en un geste. Ancienne appli : ouverture du lien de téléchargement.
(function(){
  const CFG = 'https://raw.githubusercontent.com/lito40000/pn-de-france-web/main/apk.json';
  const APK = 'https://github.com/lito40000/pn-de-france/releases/latest/download/PN-de-France.apk';
  const ls = {get(k){ try { return localStorage.getItem(k); } catch(e){ return null; } }, set(k, v){ try { localStorage.setItem(k, v); } catch(e){} }};
  function current(){
    try { if(window.PNApk) return PNApk.version(); } catch(e){}
    try { const m = /APK\s+(\d+)/.exec(window.PNUpd ? PNUpd.info() : ''); if(m) return +m[1]; } catch(e){}
    return 0;
  }
  function banner(want, note){
    if(document.getElementById('__apk')) return;
    const d = document.createElement('div'); d.id = '__apk';
    d.style.cssText = 'position:fixed;left:12px;right:12px;top:calc(12px + env(safe-area-inset-top,0px));z-index:3500;background:#141f29;color:#eef3f7;border:2px solid #ffb02e;border-radius:16px;padding:14px 14px 12px;font:15px system-ui,sans-serif;box-shadow:0 10px 30px rgba(0,0,0,.5)';
    d.innerHTML = '<b>Nouvelle version de l\'appli (1.' + want + ')</b><div style="opacity:.85;margin:4px 0 10px">' + (note || 'Améliorations') + '</div>' +
      '<div id="__apkMsg" style="font-weight:600;color:#ffb02e;margin-bottom:8px;display:none"></div>' +
      '<div style="display:flex;gap:10px"><button id="__apkLater" style="flex:1;padding:12px;border-radius:12px;border:0;background:#2a3b49;color:#eef3f7;font:700 15px system-ui">Plus tard</button>' +
      '<button id="__apkGo" style="flex:1;padding:12px;border-radius:12px;border:0;background:#ffb02e;color:#141f29;font:700 15px system-ui">Installer</button></div>';
    document.body.appendChild(d);
    const msg = t => { const m = document.getElementById('__apkMsg'); m.style.display = ''; m.textContent = t; };
    document.getElementById('__apkLater').onclick = () => { ls.set('apk.later', String(Date.now())); d.remove(); };
    document.getElementById('__apkGo').onclick = () => {
      if(window.PNApk){
        document.getElementById('__apkGo').disabled = true;
        msg('Téléchargement…');
        window.onApkProgress = p => msg(p >= 100 ? 'Téléchargé : touche « Mettre à jour »' : 'Téléchargement… ' + (p >= 0 ? p + ' %' : ''));
        window.onApkError = e => { document.getElementById('__apkGo').disabled = false; msg(e); };
        PNApk.install(APK);
      } else {
        msg('Le téléchargement s\'ouvre : à la fin, touche le fichier puis « Mettre à jour ».');
        location.href = APK;
      }
    };
  }
  async function check(){
    try {
      const later = +ls.get('apk.later') || 0;
      if(Date.now() - later < 12 * 3600e3) return;
      const r = await fetch(CFG + '?t=' + Date.now(), {cache:'no-store'});
      if(!r.ok) return;
      const c = await r.json(), have = current();
      if(have && c.version && have < c.version) banner(c.version, c.note);
    } catch(e){}
  }
  setTimeout(check, 4000);
  document.addEventListener('visibilitychange', () => { if(!document.hidden) setTimeout(check, 1500); });
})();
