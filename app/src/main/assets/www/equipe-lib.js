// Données partagées de l'équipe (annuaire + accès Imajnet).
// Elles sont publiées CHIFFRÉES dans equipe.js (dépôt public) : sans le code d'équipe, illisibles.
// Le code d'équipe et le jeton GitHub restent dans le téléphone (localStorage), jamais dans le dépôt.
(function(){
  const REPO = 'lito40000/pn-de-france-web', API = 'https://api.github.com/repos/' + REPO + '/contents/www/';
  const ITER = 600000;
  const ls = {get(k){ try { return localStorage.getItem(k); } catch(e){ return null; } },
              set(k, v){ try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch(e){} }};
  const enc = new TextEncoder(), dec = new TextDecoder();
  const b64 = u => { let s = ''; u = new Uint8Array(u); for(let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]); return btoa(s); };
  const unb64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const b64txt = t => b64(enc.encode(t)), txtb64 = s => dec.decode(unb64(s.replace(/\s/g, '')));
  const normCode = c => String(c || '').trim().toUpperCase().replace(/\s+/g, '');

  async function key(code, salt){
    const base = await crypto.subtle.importKey('raw', enc.encode(normCode(code)), 'PBKDF2', false, ['deriveKey']);
    return crypto.subtle.deriveKey({name:'PBKDF2', salt, iterations:ITER, hash:'SHA-256'}, base, {name:'AES-GCM', length:256}, false, ['encrypt', 'decrypt']);
  }
  async function encrypt(obj, code){
    const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
    const ct = await crypto.subtle.encrypt({name:'AES-GCM', iv}, await key(code, salt), enc.encode(JSON.stringify(obj)));
    return {v:1, s:b64(salt), i:b64(iv), c:b64(ct)};
  }
  async function decrypt(box, code){
    const pt = await crypto.subtle.decrypt({name:'AES-GCM', iv:unb64(box.i)}, await key(code, unb64(box.s)), unb64(box.c));
    return JSON.parse(dec.decode(pt));
  }
  const parseBox = txt => { const m = /PN_EQUIPE\s*=\s*(\{[\s\S]*\})\s*;?\s*$/.exec(txt.trim()); return m ? JSON.parse(m[1]) : null; };

  // Dernière version : directement sur GitHub si possible, sinon la copie installée avec l'appli (equipe.js).
  async function latestBox(){
    try {
      const r = await fetch(API + 'equipe.js?ref=main&t=' + Date.now(), {headers:{Accept:'application/vnd.github.raw'}, cache:'no-store'});
      if(r.ok){ const b = parseBox(await r.text()); if(b) return b; }
    } catch(e){}
    return window.PN_EQUIPE || null;
  }

  const PNE = {
    code(){ return ls.get('equipe.code') || ''; },
    setCode(c){ ls.set('equipe.code', normCode(c) || null); ls.set('equipe.box', null); },
    token(){ return ls.get('equipe.token') || ''; },
    setToken(t){ ls.set('equipe.token', String(t || '').trim() || null); },
    cached(){ try { return JSON.parse(ls.get('equipe.data')) || null; } catch(e){ return null; } },
    ok: !!(window.crypto && crypto.subtle),
    /** Renvoie {data, status} ; status : 'ok', 'nocode', 'badcode', 'none', 'nocrypto'. */
    async sync(){
      if(!PNE.ok) return {data:PNE.cached(), status:'nocrypto'};
      const code = PNE.code();
      if(!code) return {data:null, status:'nocode'};
      const box = await latestBox();
      if(!box) return {data:PNE.cached(), status:'none'};
      if(ls.get('equipe.box') === box.c.slice(-40) && PNE.cached()) return {data:PNE.cached(), status:'ok'};
      try {
        const data = await decrypt(box, code);
        ls.set('equipe.data', JSON.stringify(data)); ls.set('equipe.box', box.c.slice(-40));
        return {data, status:'ok'};
      } catch(e){ return {data:null, status:'badcode'}; }
    },
    /** Chiffre et publie les données pour toute l'équipe (nécessite le jeton GitHub de l'administrateur). */
    async publish(data){
      const code = PNE.code(), tok = PNE.token();
      if(!code) throw new Error('Entre d\'abord le code d\'équipe.');
      if(!tok) throw new Error('Entre d\'abord le jeton GitHub (administrateur).');
      data = Object.assign({}, data, {updated:new Date().toISOString()});
      const body = '// Données de l\'équipe CHIFFRÉES (illisibles sans le code d\'équipe).\nwindow.PN_EQUIPE = ' + JSON.stringify(await encrypt(data, code)) + ';\n';
      const H = {Authorization:'Bearer ' + tok, Accept:'application/vnd.github+json'};
      const get = async p => { const r = await fetch(API + p + '?ref=main&t=' + Date.now(), {headers:H, cache:'no-store'}); if(r.status === 404) return null; if(!r.ok) throw new Error(r.status === 401 ? 'Jeton GitHub refusé.' : 'GitHub : erreur ' + r.status); return r.json(); };
      const put = async (p, text, sha, msg) => { const r = await fetch(API + p, {method:'PUT', headers:H, body:JSON.stringify({message:msg, content:b64txt(text), sha:sha || undefined, branch:'main'})});
        if(!r.ok) throw new Error(r.status === 401 || r.status === 403 || r.status === 404 ? 'Jeton GitHub refusé (droits « Contents : Read and write » sur pn-de-france-web ?).' : 'GitHub : erreur ' + r.status); };
      const cur = await get('equipe.js');
      await put('equipe.js', body, cur && cur.sha, 'Équipe : mise à jour depuis l\'appli');
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', enc.encode(body)));
      const hex = Array.from(digest, x => x.toString(16).padStart(2, '0')).join('');
      for(let n = 0; n < 3; n++){
        const m = await get('manifest.json'), man = JSON.parse(txtb64(m.content));
        man.files['equipe.js'] = hex; man.updated = new Date().toISOString().slice(0, 19);
        try { await put('manifest.json', JSON.stringify(man, null, 1) + '\n', m.sha, 'Équipe : manifeste'); break; }
        catch(e){ if(n === 2) throw e; }
      }
      ls.set('equipe.data', JSON.stringify(data)); ls.set('equipe.box', null);
      return data;
    }
  };
  window.PNE = PNE;
})();
