package fr.nico.pnfrance;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

/**
 * Imajnet ouvert dans l'appli : la connexion (cookies, stockage du site) est gardée entre deux ouvertures,
 * et si Imajnet redemande l'identifiant et le mot de passe, ils sont remplis et validés automatiquement.
 * L'identifiant et le mot de passe viennent de la page (Sections › Imajnet), ils ne sont pas dans le code.
 */
public class ImajnetActivity extends Activity {
    static final String EXTRA_URL = "url", EXTRA_USER = "user", EXTRA_PASS = "pass";
    private WebView web;
    private String user = "", pass = "";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Intent in = getIntent();
        String url = in.getStringExtra(EXTRA_URL);
        if (url == null || url.isEmpty()) url = "https://www.imajnet.net/fr/";
        user = nz(in.getStringExtra(EXTRA_USER));
        pass = nz(in.getStringExtra(EXTRA_PASS));

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFF0D1B26);
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(0xFF141F29);
        int p = dp(8);
        bar.setPadding(p, p, p, p);
        TextView back = new TextView(this);
        back.setText("‹  Retour à la carte");
        back.setTextColor(0xFFEEF3F7);
        back.setTextSize(16);
        back.setPadding(dp(6), dp(6), dp(12), dp(6));
        back.setOnClickListener(v -> finish());
        TextView title = new TextView(this);
        title.setText("Imajnet");
        title.setTextColor(0xFF8FA3B3);
        title.setTextSize(15);
        title.setGravity(Gravity.END);
        bar.addView(back, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        bar.addView(title);
        root.addView(bar);

        web = new WebView(this);
        web.setBackgroundColor(Color.WHITE);
        root.addView(web, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(root);

        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, true);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setSupportMultipleWindows(false);   // les liens « nouvelle fenêtre » restent ici
        s.setMediaPlaybackRequiresUserGesture(false);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                String sch = req.getUrl().getScheme();
                if ("http".equals(sch) || "https".equals(sch)) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, req.getUrl())); } catch (Exception ignored) {}
                return true;
            }

            @Override
            public void onPageFinished(WebView view, String u) {
                autoLogin();
                CookieManager.getInstance().flush();
            }
        });

        if (state != null) web.restoreState(state);
        else web.loadUrl(url);
    }

    /** Remplit et valide le formulaire de connexion s'il apparaît (y compris s'il arrive après le chargement). */
    private void autoLogin() {
        if (user.isEmpty() || pass.isEmpty()) return;
        String js = "(function(U,P){if(window.__pnLogin)return;window.__pnLogin=1;var tries=0,done=0;"
                + "function vis(e){return e&&e.offsetParent!==null&&!e.disabled&&!e.readOnly}"
                + "function set(e,v){var d=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value');d.set.call(e,v);"
                + "['input','change','keyup','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}))})}"
                + "function go(){if(done||++tries>40)return;var pw=[].filter.call(document.querySelectorAll('input[type=password]'),vis)[0];"
                + "if(!pw){setTimeout(go,500);return}"
                + "var f=pw.form||document;var ins=[].filter.call(f.querySelectorAll('input'),function(e){return vis(e)&&/^(text|email|tel|)$/i.test(e.type||'')&&e!==pw});"
                + "var us=null;for(var i=0;i<ins.length;i++){if(ins[i].compareDocumentPosition(pw)&Node.DOCUMENT_POSITION_FOLLOWING)us=ins[i]}"
                + "us=us||ins[0];if(us&&!us.value)set(us,U);if(!pw.value)set(pw,P);done=1;"
                + "var n=0;try{n=+(sessionStorage.__pnTries||0)}catch(e){}if(n>=2)return;try{sessionStorage.__pnTries=n+1}catch(e){}"
                + "setTimeout(function(){var b=[].filter.call(f.querySelectorAll('button,input[type=submit],[role=button]'),vis);"
                + "var s=b.filter(function(x){return /connex|connect|login|log in|sign in|valider|entrer|ok/i.test((x.textContent||x.value||'')+' '+(x.getAttribute('aria-label')||''))})[0]||b.filter(function(x){return (x.type||'').toLowerCase()==='submit'})[0];"
                + "if(s)s.click();else if(pw.form){pw.form.requestSubmit?pw.form.requestSubmit():pw.form.submit()}"
                + "else pw.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',keyCode:13,bubbles:true}))},400)}"
                + "go()})(" + JSONObject.quote(user) + "," + JSONObject.quote(pass) + ")";
        web.evaluateJavascript(js, null);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        if (web != null) { web.stopLoading(); web.destroy(); }
        super.onDestroy();
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private static String nz(String s) { return s == null ? "" : s; }

    static Intent intent(Activity from, String url, String user, String pass) {
        Intent i = new Intent(from, ImajnetActivity.class);
        i.putExtra(EXTRA_URL, url);
        i.putExtra(EXTRA_USER, user);
        i.putExtra(EXTRA_PASS, pass);
        return i;
    }

    static boolean isImajnet(Uri u) {
        String h = u == null ? null : u.getHost();
        return h != null && (h.equals("imajnet.net") || h.endsWith(".imajnet.net"));
    }
}
