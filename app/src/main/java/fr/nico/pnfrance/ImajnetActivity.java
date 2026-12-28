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
    static final String EXTRA_URL = "url", EXTRA_USER = "user", EXTRA_PASS = "pass", EXTRA_LAT = "lat", EXTRA_LON = "lon";
    private WebView web;
    // La page Imajnet est gardée entre deux ouvertures (tant que l'appli tourne) : rouvrir est presque instantané.
    private static WebView sWeb;
    private static android.content.MutableContextWrapper sCtx;

    /** Appelé par la page quand Imajnet est prêt sur un point : on retient son adresse pour y aller directement la prochaine fois. */
    public static class NativeBridge {
        private final android.content.Context app;
        NativeBridge(android.content.Context app) { this.app = app; }
        @android.webkit.JavascriptInterface
        public void ready(String url) {
            if (url != null && url.startsWith("https://")) app.getSharedPreferences("imajnet", MODE_PRIVATE).edit().putString("app", url).apply();
        }
    }
    // Identifiants et point visé : partagés par la page gardée (même quand elle a été préchargée sans écran).
    private static String sUser = "", sPass = "";
    private static double sLat = Double.NaN, sLon = Double.NaN;
    private static boolean sPendingRelocate = false;
    static final String HOME = "https://www.imajnet.net/fr/";
    // Page gardée restée en erreur (ex. net::ERR_CACHE_MISS au retour sur la connexion) : on repart de zéro.
    private static boolean sFailed = false;
    private static long sLastRetry = 0;

    /** Crée (une seule fois) la page Imajnet, avec la connexion automatique branchée. */
    private static WebView ensureWeb(android.content.Context base) {
        if (sWeb != null) return sWeb;
        sCtx = new android.content.MutableContextWrapper(base);
        final android.content.Context app = base.getApplicationContext();
        WebView w = new WebView(sCtx);
        w.setBackgroundColor(Color.WHITE);
        w.addJavascriptInterface(new NativeBridge(app), "PNImajNative");
        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(w, true);
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setSupportMultipleWindows(false);   // les liens « nouvelle fenêtre » restent ici
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setGeolocationEnabled(true);
        // Fluidité : rendu par la carte graphique, page prioritaire, images gardées en cache le plus possible.
        w.setLayerType(android.view.View.LAYER_TYPE_HARDWARE, null);
        if (android.os.Build.VERSION.SDK_INT >= 26) w.setRendererPriorityPolicy(WebView.RENDERER_PRIORITY_IMPORTANT, false);
        if (android.os.Build.VERSION.SDK_INT >= 23) s.setOffscreenPreRaster(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        w.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                String sch = req.getUrl().getScheme();
                if ("http".equals(sch) || "https".equals(sch)) return false;
                try { app.startActivity(new Intent(Intent.ACTION_VIEW, req.getUrl()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); } catch (Exception ignored) {}
                return true;
            }

            @Override
            public void onPageStarted(WebView view, String u, android.graphics.Bitmap icon) { sFailed = false; autoLogin(app, view); }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, android.webkit.WebResourceError err) {
                if (!req.isForMainFrame()) return;
                sFailed = true;
                // Formulaire de connexion périmé : on recharge Imajnet (une fois par 15 s au plus, pour ne pas boucler).
                long now = android.os.SystemClock.uptimeMillis();
                boolean cacheMiss = String.valueOf(err.getDescription()).contains("ERR_CACHE_MISS");
                if (cacheMiss && (sLastRetry == 0 || now - sLastRetry > 15000)) {
                    sLastRetry = now;
                    view.post(() -> view.loadUrl(HOME));
                }
            }

            @Override
            public void onPageFinished(WebView view, String u) {
                autoLogin(app, view);
                if (sPendingRelocate) { sPendingRelocate = false; relocate(view, null); }
                CookieManager.getInstance().flush();
            }
        });
        w.setWebChromeClient(new android.webkit.WebChromeClient() {
            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, android.webkit.GeolocationPermissions.Callback cb) {
                boolean ok = app.checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED
                        || app.checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED;
                cb.invoke(origin, ok, false);
            }
        });
        w.setLongClickable(false);
        w.setOnLongClickListener(v -> true);
        w.setHapticFeedbackEnabled(false);
        sWeb = w;
        return w;
    }

    private static String startUrl(android.content.Context c, String url) {
        String saved = c.getSharedPreferences("imajnet", MODE_PRIVATE).getString("app", null);
        return saved != null ? saved : (url == null || url.isEmpty() ? HOME : url);
    }

    /**
     * Préchargement : ouvre et connecte Imajnet en arrière-plan (sans écran) quand une fiche est ouverte,
     * pour qu'il soit prêt au moment où on touche Imajnet.
     */
    static void prewarm(Activity a, String user, String pass) {
        if (sWeb != null) return;
        sUser = nz(user); sPass = nz(pass);
        sLat = Double.NaN; sLon = Double.NaN;
        WebView w = ensureWeb(a);
        // Posée derrière la carte (cachée par elle) : elle a une vraie taille et se charge normalement.
        ViewGroup content = a.findViewById(android.R.id.content);
        if (content != null) content.addView(w, 0, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        w.loadUrl(startUrl(a, HOME));
    }

    /** Va au point visé dans la page déjà ouverte ; si elle n'est pas prête, recharge (ou attend la fin du chargement). */
    private static void relocate(WebView w, String reloadUrl) {
        String target = Double.isNaN(sLat) || Double.isNaN(sLon) ? "null" : "{lat:" + sLat + ",lon:" + sLon + "}";
        w.evaluateJavascript("(function(){window.__pnTarget=" + target + ";if(window.__pnTarget&&window.__pnRelocate){window.__pnRelocate();return 'ok'}return window.__pnTarget?'reload':'ok'})()",
                v -> { if (reloadUrl != null && v != null && v.contains("reload")) w.loadUrl(reloadUrl); });
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Intent in = getIntent();
        String url = in.getStringExtra(EXTRA_URL);
        if (url == null || url.isEmpty()) url = HOME;
        sUser = nz(in.getStringExtra(EXTRA_USER));
        sPass = nz(in.getStringExtra(EXTRA_PASS));
        sLat = in.getDoubleExtra(EXTRA_LAT, Double.NaN);
        sLon = in.getDoubleExtra(EXTRA_LON, Double.NaN);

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

        boolean reuse = sWeb != null;
        web = ensureWeb(this);
        if (web.getParent() instanceof ViewGroup) ((ViewGroup) web.getParent()).removeView(web);
        sCtx.setBaseContext(this);
        root.addView(web, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(root);

        final String start = Double.isNaN(sLat) ? url : startUrl(this, url);
        if (!reuse) {
            web.loadUrl(start);
        } else if (sFailed) {
            sFailed = false;
            web.loadUrl(start);               // la page gardée était en erreur : on recharge
        } else if (web.getProgress() < 100) {
            sPendingRelocate = true;          // préchargement encore en cours : on ira au point à la fin du chargement
        } else {
            relocate(web, start);             // déjà prêt : on va juste au point
        }
    }

    /** Remplit et valide le formulaire de connexion s'il apparaît (y compris s'il arrive après le chargement). */
    private static void autoLogin(android.content.Context c, WebView w) {
        String code = script(c);
        if (code == null) return;
        String target = Double.isNaN(sLat) || Double.isNaN(sLon) ? "null" : "{lat:" + sLat + ",lon:" + sLon + "}";
        String js = "window.__pnTarget=" + target + ";" + code.trim() + "(" + JSONObject.quote(sUser) + "," + JSONObject.quote(sPass) + ");";
        w.evaluateJavascript(js, null);
    }

    /** Script de connexion : version mise à jour à distance si elle existe, sinon celle de l'APK. */
    private static String script(android.content.Context c) {
        java.io.File f = WebUpdater.file(c, "file:///android_asset/www/imajnet-login.js");
        if (f != null) { String t = WebUpdater.readText(f); if (t != null) return t; }
        try {
            java.io.InputStream in = c.getAssets().open("www/imajnet-login.js");
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            in.close();
            return out.toString("UTF-8");
        } catch (Exception e) { return null; }
    }

    // Boutons de volume = un VRAI doigt sur les flèches ↑ / ↓ d'Imajnet (touchers Android envoyés à la page) :
    // appui court = une photo, appui long = défilement d'Imajnet à sa vitesse maximale, comme au doigt.
    // La page indique où sont les flèches (__pnArrowXY, mis à jour à distance) ; si elle ne les trouve pas,
    // on revient à l'ancienne méthode (__pnHold).
    private int stepDir = 0;
    private boolean keyHeld = false, touching = false, jsHold = false;
    private long touchDownAt = 0;
    private float touchX, touchY;

    private void hold(int dir) {
        stepDir = dir;
        if (web != null) web.evaluateJavascript("window.__pnHold?window.__pnHold(" + dir + "):(" + dir + "&&window.__pnStep&&window.__pnStep(" + dir + "))", null);
    }

    // Doigt maintenu : un vrai doigt bouge toujours un tout petit peu. Sans ces micro-mouvements, Android
    // peut prendre l'appui pour un « appui long » et l'annuler, ce qui arrête le défilement d'Imajnet.
    private final android.os.Handler moveLoop = new android.os.Handler(android.os.Looper.getMainLooper());
    private boolean fingerDown = false;
    private int wiggle = 0;
    private final Runnable keepAlive = new Runnable() {
        @Override public void run() {
            if (!fingerDown || web == null) return;
            long now = android.os.SystemClock.uptimeMillis();
            float d = (wiggle++ % 2 == 0) ? 0.6f : -0.6f;
            android.view.MotionEvent e = android.view.MotionEvent.obtain(touchDownAt, now, android.view.MotionEvent.ACTION_MOVE, touchX + d, touchY, 0);
            e.setSource(android.view.InputDevice.SOURCE_TOUCHSCREEN);
            web.dispatchTouchEvent(e);
            e.recycle();
            moveLoop.postDelayed(this, 60);
        }
    };

    private void touch(int action) {
        long now = android.os.SystemClock.uptimeMillis();
        if (action == android.view.MotionEvent.ACTION_DOWN) touchDownAt = now;
        android.view.MotionEvent e = android.view.MotionEvent.obtain(touchDownAt, now, action, touchX, touchY, 0);
        e.setSource(android.view.InputDevice.SOURCE_TOUCHSCREEN);
        web.dispatchTouchEvent(e);
        e.recycle();
        if (action == android.view.MotionEvent.ACTION_DOWN) { fingerDown = true; moveLoop.removeCallbacks(keepAlive); moveLoop.postDelayed(keepAlive, 60); }
        else if (action == android.view.MotionEvent.ACTION_UP || action == android.view.MotionEvent.ACTION_CANCEL) { fingerDown = false; moveLoop.removeCallbacks(keepAlive); }
    }

    // Double appui sur volume + ou − : avance (ou recule) en continu, comme un doigt laissé sur la flèche,
    // jusqu'au prochain appui sur le volume.
    private int cruise = 0, lastDir = 0;
    private long lastPress = 0;

    private final android.os.Handler fastLoop = new android.os.Handler(android.os.Looper.getMainLooper());
    private int fastMs = 0;
    private final Runnable fastTap = new Runnable() {
        @Override public void run() {
            if (cruise == 0 || fastMs <= 0) return;
            touch(android.view.MotionEvent.ACTION_DOWN);
            touch(android.view.MotionEvent.ACTION_UP);
            fastLoop.postDelayed(this, fastMs);
        }
    };

    private void startCruise(int dir) {
        volumeUp();
        cruise = dir;
        if (web == null) return;
        // La page dit comment aller vite : "taps:40" = vrais touchers rapides toutes les 40 ms ; "hold" = doigt posé.
        web.evaluateJavascript("(function(){window.__pnCruise&&window.__pnCruise(" + dir + ");var m=(window.__pnFastMode&&window.__pnFastMode())||'taps:40';var xy=(window.__pnArrowXY&&window.__pnArrowXY(" + dir + ",1))||'';return m+'|'+xy})()", v -> {
            if (cruise != dir) return;
            String r = v == null ? "" : v.replace("\"", "");
            String[] parts = r.split("\\|", -1);
            String mode = parts.length > 0 ? parts[0] : "taps:40";
            String[] p = parts.length > 1 ? parts[1].split(",") : new String[0];
            if (p.length == 4) {
                try {
                    float cw = Float.parseFloat(p[2]), ch = Float.parseFloat(p[3]);
                    touchX = Float.parseFloat(p[0]) * web.getWidth() / cw;
                    touchY = Float.parseFloat(p[1]) * web.getHeight() / ch;
                    if (mode.startsWith("taps:")) {
                        try { fastMs = Math.max(15, Integer.parseInt(mode.substring(5).trim())); } catch (NumberFormatException e) { fastMs = 40; }
                        fastLoop.post(fastTap);
                    } else {
                        touch(android.view.MotionEvent.ACTION_DOWN);
                        touching = true;
                    }
                    return;
                } catch (Exception ignored) {}
            }
            jsHold = true;
            hold(dir);
        });
    }

    private void stopCruise() {
        cruise = 0;
        fastMs = 0;
        fastLoop.removeCallbacks(fastTap);
        volumeUp();
        if (web != null) web.evaluateJavascript("window.__pnCruise&&window.__pnCruise(0)", null);
    }

    private void volumeDown(int dir) {
        keyHeld = true;
        stepDir = dir;
        if (web == null) return;
        web.evaluateJavascript("(window.__pnArrowXY&&window.__pnArrowXY(" + dir + ",1))||''", v -> {
            String xy = v == null ? "" : v.replace("\"", "");
            String[] p = xy.split(",");
            if (p.length == 2 || p.length == 4) {
                try {
                    touchX = Float.parseFloat(p[0]);
                    touchY = Float.parseFloat(p[1]);
                    if (p.length == 4) {   // position en px CSS + taille de la page : on convertit avec la taille réelle de la vue
                        float cw = Float.parseFloat(p[2]), ch = Float.parseFloat(p[3]);
                        if (cw > 0 && ch > 0) { touchX = touchX * web.getWidth() / cw; touchY = touchY * web.getHeight() / ch; }
                    }
                    touch(android.view.MotionEvent.ACTION_DOWN);
                    touching = true;
                    if (!keyHeld) { touch(android.view.MotionEvent.ACTION_UP); touching = false; }   // touche déjà relâchée
                    return;
                } catch (NumberFormatException ignored) {}
            }
            jsHold = true;
            hold(dir);
            if (!keyHeld) { hold(0); jsHold = false; }
        });
    }

    private void volumeUp() {
        keyHeld = false;
        if (touching) { touch(android.view.MotionEvent.ACTION_UP); touching = false; }
        if (jsHold) { hold(0); jsHold = false; }
        stepDir = 0;
    }

    /** Les touches de volume passent par ici avant la page (la WebView pourrait sinon les garder). */
    @Override
    public boolean dispatchKeyEvent(android.view.KeyEvent ev) {
        int code = ev.getKeyCode();
        if (code == android.view.KeyEvent.KEYCODE_VOLUME_UP || code == android.view.KeyEvent.KEYCODE_VOLUME_DOWN) {
            if (ev.getAction() == android.view.KeyEvent.ACTION_DOWN) return onKeyDown(code, ev);
            if (ev.getAction() == android.view.KeyEvent.ACTION_UP) return onKeyUp(code, ev);
            return true;
        }
        return super.dispatchKeyEvent(ev);
    }

    @Override
    public boolean onKeyDown(int code, android.view.KeyEvent ev) {
        if (code == android.view.KeyEvent.KEYCODE_VOLUME_UP || code == android.view.KeyEvent.KEYCODE_VOLUME_DOWN) {
            int dir = code == android.view.KeyEvent.KEYCODE_VOLUME_UP ? 1 : -1;
            if (ev.getRepeatCount() > 0) return true;
            long now = android.os.SystemClock.uptimeMillis();
            if (now - lastPress < 450 && lastDir == dir) {   // double appui, le 2e maintenu : avance rapide tant qu'on tient
                lastPress = 0;
                startCruise(dir);
                return true;
            }
            lastPress = now; lastDir = dir;
            if (stepDir != 0 && stepDir != dir) volumeUp();
            volumeDown(dir);
            return true;
        }
        return super.onKeyDown(code, ev);
    }

    @Override
    public boolean onKeyUp(int code, android.view.KeyEvent ev) {
        if (code == android.view.KeyEvent.KEYCODE_VOLUME_UP || code == android.view.KeyEvent.KEYCODE_VOLUME_DOWN) {
            if (cruise != 0) { stopCruise(); return true; }      // on lâche : fin de l'avance rapide
            volumeUp();
            return true;
        }
        return super.onKeyUp(code, ev);
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (cruise != 0) stopCruise(); else if (stepDir != 0) volumeUp();
        CookieManager.getInstance().flush();
    }


    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        // Pas de retour vers la page de connexion : elle a déjà été validée et s'afficherait en erreur.
        android.webkit.WebBackForwardList h = web.copyBackForwardList();
        int i = h.getCurrentIndex();
        String prev = i > 0 ? h.getItemAtIndex(i - 1).getUrl() : null;
        if (web.canGoBack() && prev != null && !prev.contains("sso.imajnet.net")) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        // On garde la page Imajnet pour la prochaine ouverture : on la détache seulement de cet écran.
        if (web != null && web.getParent() instanceof ViewGroup) ((ViewGroup) web.getParent()).removeView(web);
        if (sCtx != null && sWeb == web) sCtx.setBaseContext(getApplicationContext());
        super.onDestroy();
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private static String nz(String s) { return s == null ? "" : s; }

    static Intent intent(Activity from, String url, String user, String pass, double lat, double lon) {
        Intent i = intent(from, url, user, pass);
        i.putExtra(EXTRA_LAT, lat);
        i.putExtra(EXTRA_LON, lon);
        return i;
    }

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
