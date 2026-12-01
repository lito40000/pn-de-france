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

import org.json.JSONObject;

public class MainActivity extends Activity {
    private static final int REQ_LOC = 1;
    private WebView web;
    private GeolocationPermissions.Callback pendingGeo;
    private String pendingOrigin;
    private TileCache cache;
    private static final int REQ_LOC_NATIVE = 2;
    private static final int REQ_NOTIF = 3;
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

    /** Changement d'astreinte : connexion Microsoft SNCF, appels Graph, notifications. */
    public class AstreinteBridge {
        @JavascriptInterface
        public boolean isLoggedIn() { return Auth.loggedIn(MainActivity.this); }

        @JavascriptInterface
        public void login(String clientId, String hint) {
            runOnUiThread(() -> {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Auth.authorizeUri(MainActivity.this, clientId, hint)));
                } catch (Exception e) {
                    js("window.onAuthDone&&window.onAuthDone(false," + JSONObject.quote(String.valueOf(e.getMessage())) + ")");
                }
            });
        }

        @JavascriptInterface
        public void logout() { Auth.logout(MainActivity.this); }

        @JavascriptInterface
        public void setPref(String key, String value) { Auth.prefs(MainActivity.this).edit().putString(key, value).apply(); }

        @JavascriptInterface
        public void markSeen(String csv) { Auth.markSeen(MainActivity.this, csv); }

        @JavascriptInterface
        public void enableAlerts() {
            runOnUiThread(() -> {
                if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, REQ_NOTIF);
                }
                try { Auth.schedule(MainActivity.this); } catch (Exception ignored) {}
            });
        }

        @JavascriptInterface
        public void http(String id, String method, String url, String body, String type, String ifMatch, boolean b64) {
            new Thread(() -> {
                String cb;
                try {
                    Auth.Res r = Auth.call(MainActivity.this, method, url,
                            body == null || (body.isEmpty() && !"POST".equals(method)) ? null : body, type, ifMatch, b64);
                    cb = JSONObject.quote(id) + "," + (r.code < 300) + "," + r.code + "," + JSONObject.quote(r.body) + "," + JSONObject.quote(r.etag);
                } catch (Exception e) {
                    cb = JSONObject.quote(id) + ",false,0," + JSONObject.quote(String.valueOf(e.getMessage())) + ",\"\"";
                }
                js("window.__cb&&window.__cb(" + cb + ")");
            }).start();
        }
    }

    private void handleIntent(Intent i) {
        if (i == null) return;
        Uri d = i.getData();
        if (d != null && "pnfrance".equals(d.getScheme()) && "auth".equals(d.getHost())) {
            i.setData(null);
            new Thread(() -> {
                String res;
                try {
                    Auth.exchangeCode(MainActivity.this, d);
                    res = "true,''";
                } catch (Exception e) {
                    res = "false," + JSONObject.quote(String.valueOf(e.getMessage()));
                }
                js("window.onAuthDone&&window.onAuthDone(" + res + ")");
            }).start();
        }
    }

    private String startUrl(Intent i) {
        boolean ast = i != null && ("astreinte".equals(i.getStringExtra("open"))
                || (i.getData() != null && "pnfrance".equals(i.getData().getScheme())));
        return "file:///android_asset/www/" + (ast ? "astreinte.html" : "index.html");
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        if (web != null && "astreinte".equals(i.getStringExtra("open")) && !String.valueOf(web.getUrl()).endsWith("astreinte.html")) {
            loadPage(startUrl(i));
        }
        handleIntent(i);
    }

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

    public class UpdBridge {
        @JavascriptInterface
        public void reload() { runOnUiThread(() -> loadPage(currentPage)); }

        @JavascriptInterface
        public String info() { return WebUpdater.info(MainActivity.this); }
    }

    /** Mise à jour à distance des pages (dépôt public pn-de-france-web). */
    private void checkWebUpdate() {
        new Thread(() -> { if (WebUpdater.check(getApplicationContext())) js(UPDATE_BANNER); }).start();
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
        web.addJavascriptInterface(new AstreinteBridge(), "PNAuth");
        web.addJavascriptInterface(new UpdBridge(), "PNUpd");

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
        handleIntent(getIntent());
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
