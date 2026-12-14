package fr.nico.pnfrance;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.webkit.JavascriptInterface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.webkit.GeolocationPermissions;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final int REQ_LOC = 1;
    private WebView web;
    private GeolocationPermissions.Callback pendingGeo;
    private String pendingOrigin;
    private TileCache cache;
    private static final int REQ_LOC_NATIVE = 2;
    private LocationManager lm;
    private boolean locWanted = false, locRunning = false;
    private final LocationListener locListener = new LocationListener() {
        @Override public void onLocationChanged(Location l) { sendLoc(l); }
        @Override public void onProviderEnabled(String p) {}
        @Override public void onProviderDisabled(String p) {}
        @Override public void onStatusChanged(String p, int st, Bundle b) {}
    };

    /** Location for the web page, from Android directly (more reliable than the WebView's). */
    public class LocBridge {
        @JavascriptInterface
        public void start() { runOnUiThread(() -> { locWanted = true; startLoc(); }); }
    }

    private String startUrl(Intent i) { return "file:///android_asset/www/index.html"; }

    private void js(String code) { runOnUiThread(() -> web.evaluateJavascript(code, null)); }

    private void sendLoc(Location l) {
        if (l == null) return;
        js("window.onNativePos&&window.onNativePos(" + l.getLatitude() + "," + l.getLongitude() + "," + (l.hasAccuracy() ? l.getAccuracy() : 50) + ")");
    }

    @SuppressWarnings("MissingPermission")
    private void startLoc() {
        if (!hasLocation()) {
            requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION}, REQ_LOC_NATIVE);
            return;
        }
        if (lm == null) lm = (LocationManager) getSystemService(LOCATION_SERVICE);
        boolean any = false;
        Location best = null;
        for (String p : new String[]{LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER}) {
            try {
                if (!lm.isProviderEnabled(p)) continue;
                any = true;
                Location last = lm.getLastKnownLocation(p);
                if (last != null && (best == null || last.getTime() > best.getTime())) best = last;
                if (!locRunning) lm.requestLocationUpdates(p, 2000, 3, locListener);
            } catch (Exception ignored) {}
        }
        if (!any) { js("window.onNativeLocErr&&window.onNativeLocErr('Active la localisation (GPS) du téléphone')"); return; }
        locRunning = true;
        sendLoc(best);
    }

    private void stopLoc() {
        if (lm != null && locRunning) { try { lm.removeUpdates(locListener); } catch (Exception ignored) {} }
        locRunning = false;
    }

    @Override protected void onPause() { super.onPause(); stopLoc(); }
    @Override protected void onResume() { super.onResume(); if (locWanted && web != null) startLoc(); checkWebUpdate(); }

    private static final String UPDATE_BANNER = "window.onAppUpdate?window.onAppUpdate():(function(){if(document.getElementById('__upd'))return;var d=document.createElement('div');d.id='__upd';"
            + "d.textContent='Nouvelle version disponible \u2014 touchez pour mettre \u00e0 jour';"
            + "d.style.cssText='position:fixed;left:12px;right:12px;bottom:calc(14px + env(safe-area-inset-bottom,0px));z-index:2147483647;background:#141f29;color:#eef3f7;border:1px solid #2a3b49;font:600 15px system-ui,sans-serif;padding:14px 16px;border-radius:14px;text-align:center;box-shadow:0 10px 30px rgba(0,0,0,.5)';"
            + "d.onclick=function(){window.PNUpd?PNUpd.reload():location.reload()};document.body.appendChild(d)})()";

    private String currentPage = "file:///android_asset/www/index.html";

    /** Charge une page de l'appli, dans sa version téléchargée si elle existe. */
    private void loadPage(String url) {
        String clean = url.split("[?#]")[0];
        currentPage = clean;
        java.io.File f = WebUpdater.file(this, clean);
        String html = f == null ? null : WebUpdater.readText(f);
        if (html != null) web.loadDataWithBaseURL(url, html, "text/html", "UTF-8", url);
        else web.loadUrl(url);
    }

    /** Ouvre Imajnet dans l'appli (connexion gardée, identifiant et mot de passe remplis automatiquement). */
    public class ImajBridge {
        @JavascriptInterface
        public void open(String url, String user, String pass) {
            runOnUiThread(() -> startActivity(ImajnetActivity.intent(MainActivity.this, url, user, pass)));
        }

        /** Préchargement d'Imajnet en arrière-plan (connexion faite d'avance). */
        @JavascriptInterface
        public void prewarm(String user, String pass) {
            runOnUiThread(() -> ImajnetActivity.prewarm(MainActivity.this, user, pass));
        }

        /** Idem, en plaçant la « position » vue par Imajnet sur le PN choisi. */
        @JavascriptInterface
        public void openAt(String url, String user, String pass, double lat, double lon) {
            runOnUiThread(() -> startActivity(ImajnetActivity.intent(MainActivity.this, url, user, pass, lat, lon)));
        }
    }

    /** Incidents de l'équipe : réglage de la veille (notifications) et incidents reçus. */
    private String pendingIncident;
    private static final int REQ_NOTIF = 3, REQ_FILE = 4;
    private android.webkit.ValueCallback<Uri[]> fileCb;
    private Uri camUri;

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_UNKNOWN) {
            if (pendingApk != null && Build.VERSION.SDK_INT >= 26 && getPackageManager().canRequestPackageInstalls()) openInstaller(pendingApk);
            return;
        }
        if (req != REQ_FILE || fileCb == null) return;
        Uri[] out = null;
        if (res == RESULT_OK) {
            if (data != null && data.getData() != null) out = new Uri[]{data.getData()};
            else if (camUri != null) {
                java.io.File f = new java.io.File(PhotoProvider.dir(this), camUri.getLastPathSegment());
                if (f.length() > 0) out = new Uri[]{camUri};
            }
        }
        fileCb.onReceiveValue(out);
        fileCb = null;
    }

    public class IncBridge {
        @JavascriptInterface
        public void configure(String topic, String key, String device) {
            IncidentService.configure(getApplicationContext(), topic, key, device);
            runOnUiThread(() -> {
                if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIF);
            });
        }

        @JavascriptInterface
        public void disable() { IncidentService.disable(getApplicationContext()); }

        @JavascriptInterface
        public String list() { return IncidentService.list(getApplicationContext()); }

        @JavascriptInterface
        public String pending() { String p = pendingIncident; pendingIncident = null; return p == null ? "" : p; }

        /** « ok » si les notifications sont autorisées et la batterie ne bride pas l'appli. */
        @JavascriptInterface
        public String status() {
            boolean notif = Build.VERSION.SDK_INT < 33 || checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
            boolean batt = true;
            try {
                android.os.PowerManager pm = (android.os.PowerManager) getSystemService(POWER_SERVICE);
                batt = pm.isIgnoringBatteryOptimizations(getPackageName());
            } catch (Exception ignored) {}
            return (notif ? "notif" : "nonotif") + "," + (batt ? "batt" : "nobatt") + "," + (IncidentService.configured(MainActivity.this) ? "on" : "off");
        }

        /** Demande de ne pas brider l'appli (sinon le téléphone peut couper la veille en veille prolongée). */
        @JavascriptInterface
        public void battery() {
            runOnUiThread(() -> {
                try {
                    Intent i = new Intent(android.provider.Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + getPackageName()));
                    startActivity(i);
                } catch (Exception e) {
                    try { startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()))); } catch (Exception ignored) {}
                }
            });
        }

        @JavascriptInterface
        public void notifSettings() {
            runOnUiThread(() -> {
                try {
                    Intent i = new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS);
                    i.putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName());
                    startActivity(i);
                } catch (Exception ignored) {}
            });
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        String id = intent == null ? null : intent.getStringExtra("incident");
        if (id != null && web != null) js("window.PNI?PNI.focus(" + org.json.JSONObject.quote(id) + "):0");
    }

    /** Mise à jour de l'appli elle-même : téléchargée dans l'appli puis installée en un geste. */
    public class ApkBridge {
        @JavascriptInterface
        public int version() { return WebUpdater.apkVersion(MainActivity.this); }

        @JavascriptInterface
        public void install(String url) {
            new Thread(() -> {
                try {
                    java.io.File f = new java.io.File(PhotoProvider.dir(MainActivity.this, "apk"), "PN-de-France.apk");
                    java.net.HttpURLConnection c = (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
                    c.setInstanceFollowRedirects(true);
                    c.setConnectTimeout(20000);
                    c.setReadTimeout(60000);
                    c.setRequestProperty("User-Agent", "PN-de-France-Android");
                    int code = c.getResponseCode();
                    for (int hop = 0; hop < 5 && (code == 301 || code == 302 || code == 303 || code == 307 || code == 308); hop++) {
                        String loc = c.getHeaderField("Location");
                        c.disconnect();
                        c = (java.net.HttpURLConnection) new java.net.URL(new java.net.URL(c.getURL(), loc).toString()).openConnection();
                        c.setConnectTimeout(20000);
                        c.setReadTimeout(60000);
                        code = c.getResponseCode();
                    }
                    if (code != 200) throw new Exception("erreur " + code);
                    long total = c.getContentLengthLong(), got = 0;
                    java.io.InputStream in = c.getInputStream();
                    java.io.FileOutputStream out = new java.io.FileOutputStream(f);
                    byte[] buf = new byte[65536];
                    int n, last = -1;
                    while ((n = in.read(buf)) > 0) {
                        out.write(buf, 0, n);
                        got += n;
                        int pc = total > 0 ? (int) (got * 100 / total) : -1;
                        if (pc != last) { last = pc; js("window.onApkProgress&&onApkProgress(" + pc + ")"); }
                    }
                    out.close();
                    in.close();
                    c.disconnect();
                    js("window.onApkProgress&&onApkProgress(100)");
                    runOnUiThread(() -> openInstaller(f));
                } catch (Exception e) {
                    js("window.onApkError&&onApkError(" + org.json.JSONObject.quote(String.valueOf(e.getMessage())) + ")");
                }
            }).start();
        }
    }

    private java.io.File pendingApk;
    private static final int REQ_UNKNOWN = 5;

    private void openInstaller(java.io.File f) {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            pendingApk = f;
            js("window.onApkError&&onApkError('Autorise « Installer des applis inconnues » pour PN de France, puis reviens')");
            try {
                startActivityForResult(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())), REQ_UNKNOWN);
            } catch (Exception ignored) {}
            return;
        }
        Intent i = new Intent(Intent.ACTION_VIEW);
        i.setDataAndType(PhotoProvider.uriFor(f), "application/vnd.android.package-archive");
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        try { startActivity(i); }
        catch (Exception e) { js("window.onApkError&&onApkError('Installation impossible')"); }
    }

    /** Ouvre une autre appli installée (ex. Ma Gare SNCF) ; false si elle n'est pas installée. */
    public class AppBridge {
        @JavascriptInterface
        public boolean open(String pkg) {
            try {
                Intent i = getPackageManager().getLaunchIntentForPackage(pkg);
                if (i == null) return false;
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
                return true;
            } catch (Exception e) { return false; }
        }
    }

    public class UpdBridge {
        @JavascriptInterface
        public void reload() { runOnUiThread(() -> loadPage(currentPage)); }

        @JavascriptInterface
        public String info() { return WebUpdater.info(MainActivity.this); }
    }

    /** Mise à jour à distance des pages (dépôt public pn-de-france-web). */
    private void checkWebUpdate() {
        new Thread(() -> WebUpdater.check(getApplicationContext(), () -> js(UPDATE_BANNER))).start();
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        WebUpdater.prepare(this);
        web = new WebView(this);
        web.setBackgroundColor(0xFF0D1B26);
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowFileAccessFromFileURLs(true);
        s.setTextZoom(100);

        cache = new TileCache(this);
        web.addJavascriptInterface(cache, "PNCache");
        web.addJavascriptInterface(new LocBridge(), "PNLoc");
        web.addJavascriptInterface(new UpdBridge(), "PNUpd");
        web.addJavascriptInterface(new ImajBridge(), "PNImaj");
        web.addJavascriptInterface(new IncBridge(), "PNInc");
        web.addJavascriptInterface(new ApkBridge(), "PNApk");
        web.addJavascriptInterface(new AppBridge(), "PNApp");
        pendingIncident = getIntent() == null ? null : getIntent().getStringExtra("incident");
        try { IncidentService.start(getApplicationContext()); } catch (Throwable ignored) {}
        showLastCrash();

        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap icon) {
                if (url != null && url.startsWith("file:///android_asset/www/")) currentPage = url.split("[?#]")[0];
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return handle(req.getUrl());
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                String url = req.getUrl().toString();
                WebResourceResponse upd = WebUpdater.intercept(MainActivity.this, url);
                if (upd != null) return upd;
                if ("GET".equals(req.getMethod()) && TileCache.handles(url)) return cache.intercept(url);
                return null;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            /** « Ajouter une photo » : appareil photo ou galerie. */
            @Override
            public boolean onShowFileChooser(WebView v, android.webkit.ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                pick.setType("image/*");
                Intent chooser = Intent.createChooser(pick, "Photo de l'incident");
                try {
                    java.io.File f = new java.io.File(PhotoProvider.dir(MainActivity.this), "incident-" + System.currentTimeMillis() + ".jpg");
                    camUri = PhotoProvider.uriFor(f);
                    Intent cam = new Intent(android.provider.MediaStore.ACTION_IMAGE_CAPTURE);
                    cam.putExtra(android.provider.MediaStore.EXTRA_OUTPUT, camUri);
                    cam.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    cam.setClipData(android.content.ClipData.newRawUri("", camUri));
                    chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{cam});
                } catch (Exception e) { camUri = null; }
                try { startActivityForResult(chooser, REQ_FILE); }
                catch (Exception e) { fileCb.onReceiveValue(null); fileCb = null; return false; }
                return true;
            }

            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback cb) {
                if (hasLocation()) {
                    cb.invoke(origin, true, false);
                } else {
                    pendingGeo = cb;
                    pendingOrigin = origin;
                    requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                            Manifest.permission.ACCESS_COARSE_LOCATION}, REQ_LOC);
                }
            }
        });

        if (state != null) web.restoreState(state);
        else loadPage(startUrl(getIntent()));
        // L'ancien « changement d'astreinte » vérifiait des demandes en arrière-plan : on l'arrête.
        try { ((android.app.job.JobScheduler) getSystemService(JOB_SCHEDULER_SERVICE)).cancelAll(); } catch (Exception ignored) {}
        getSharedPreferences("astreinte", MODE_PRIVATE).edit().clear().apply();   // jetons de connexion devenus inutiles
    }

    /** Après un plantage : affiche ce qui s'est passé (à envoyer en capture pour correction). */
    private void showLastCrash() {
        java.io.File f = App.crashFile(this);
        if (!f.isFile()) return;
        String txt = WebUpdater.readText(f);
        f.delete();
        if (txt == null) return;
        final String full = txt;
        String shown = txt.length() > 1800 ? txt.substring(0, 1800) + "…" : txt;
        android.widget.TextView tv = new android.widget.TextView(this);
        tv.setText(shown);
        tv.setTextSize(11);
        tv.setTextIsSelectable(true);
        tv.setPadding(40, 20, 40, 20);
        android.widget.ScrollView sv = new android.widget.ScrollView(this);
        sv.addView(tv);
        new android.app.AlertDialog.Builder(this)
                .setTitle("L'appli a planté la dernière fois")
                .setMessage("Fais une capture d'écran de ce texte et envoie-la pour correction.")
                .setView(sv)
                .setPositiveButton("Copier", (d, w) -> {
                    android.content.ClipboardManager cm = (android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                    cm.setPrimaryClip(android.content.ClipData.newPlainText("Plantage PN de France", full));
                    Toast.makeText(this, "Copié", Toast.LENGTH_SHORT).show();
                })
                .setNegativeButton("Fermer", null)
                .show();
    }

    private boolean hasLocation() {
        return checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED;
    }

    private boolean handle(Uri uri) {
        String scheme = uri.getScheme();
        if ("file".equals(scheme)) {
            String u = uri.toString();
            if (WebUpdater.file(this, u) != null) { loadPage(u); return true; }
            return false;
        }
        if (ImajnetActivity.isImajnet(uri)) { startActivity(ImajnetActivity.intent(this, uri.toString(), "", "")); return true; }
        if (WebActivity.handles(uri)) { startActivity(WebActivity.intent(this, uri.toString(), "Horaires en gare")); return true; }
        Intent i = new Intent(Intent.ACTION_VIEW, uri);
        if ("google.navigation".equals(scheme)) i.setPackage("com.google.android.apps.maps");
        try {
            if ("geo".equals(scheme)) startActivity(Intent.createChooser(i, "Ouvrir avec…"));
            else startActivity(i);
        } catch (ActivityNotFoundException e) {
            if ("google.navigation".equals(scheme)) {
                String q = uri.getSchemeSpecificPart().replace("q=", "").split("&")[0];
                handle(Uri.parse("https://www.google.com/maps/dir/?api=1&destination=" + q + "&travelmode=driving"));
            } else {
                Toast.makeText(this, "Aucune appli pour ouvrir ce lien", Toast.LENGTH_SHORT).show();
            }
        }
        return true;
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        if (code == REQ_LOC_NATIVE) {
            if (hasLocation()) startLoc();
            else js("window.onNativeLocErr&&window.onNativeLocErr('Autorise la localisation pour PN de France dans les réglages du téléphone')");
            return;
        }
        if (code == REQ_LOC && pendingGeo != null) {
            pendingGeo.invoke(pendingOrigin, hasLocation(), false);
            pendingGeo = null;
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        web.evaluateJavascript("window.closeSheetIfOpen && window.closeSheetIfOpen()", v -> {
            if ("true".equals(v)) return;
            if (web.canGoBack()) web.goBack();
            else MainActivity.super.onBackPressed();
        });
    }
}
