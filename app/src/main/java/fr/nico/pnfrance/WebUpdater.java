package fr.nico.pnfrance;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.util.Base64;
import android.webkit.WebResourceResponse;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.security.MessageDigest;
import java.util.Iterator;

/**
 * Mise à jour à distance des pages de l'appli (sans réinstaller l'APK).
 * Les pages publiées dans le dépôt public pn-de-france-web (www/manifest.json) sont téléchargées
 * dans le stockage de l'appli et remplacent celles de l'APK. Une nouvelle APK efface ces copies.
 */
public final class WebUpdater {
    static final String BASE = "https://raw.githubusercontent.com/lito40000/pn-de-france-web/main/www/";
    private static final String PREFIX = "file:///android_asset/www/";
    private static long lastCheck = 0;

    private WebUpdater() {}

    private static File dir(Context c) { return new File(c.getFilesDir(), "www"); }

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences("webupdate", Context.MODE_PRIVATE); }

    @SuppressWarnings("deprecation")
    static int apkVersion(Context c) {
        try {
            PackageInfo p = c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
            return p.versionCode;
        } catch (Exception e) { return 0; }
    }

    /** Une APK plus récente apporte ses propres pages : on oublie les copies téléchargées. */
    static void prepare(Context c) {
        int vc = apkVersion(c);
        if (prefs(c).getInt("apk", -1) != vc) {
            delete(dir(c));
            prefs(c).edit().putInt("apk", vc).apply();
        }
    }

    private static void delete(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) delete(k);
        f.delete();
    }

    private static boolean safe(String path) {
        return !path.isEmpty() && !path.startsWith("/") && !path.contains("..") && !path.contains("\\");
    }

    private static String mime(String p) {
        String l = p.toLowerCase();
        if (l.endsWith(".html")) return "text/html";
        if (l.endsWith(".js")) return "application/javascript";
        if (l.endsWith(".css")) return "text/css";
        if (l.endsWith(".json")) return "application/json";
        if (l.endsWith(".png")) return "image/png";
        if (l.endsWith(".jpg") || l.endsWith(".jpeg")) return "image/jpeg";
        if (l.endsWith(".svg")) return "image/svg+xml";
        if (l.endsWith(".webp")) return "image/webp";
        return "application/octet-stream";
    }

    /** Sert la version téléchargée d'une page si elle existe. */
    static WebResourceResponse intercept(Context c, String url) {
        if (!url.startsWith(PREFIX)) return null;
        String path = url.substring(PREFIX.length());
        int q = path.indexOf('?');
        if (q >= 0) path = path.substring(0, q);
        int h = path.indexOf('#');
        if (h >= 0) path = path.substring(0, h);
        if (!safe(path)) return null;
        File f = new File(dir(c), path);
        if (!f.isFile()) return null;
        try {
            return new WebResourceResponse(mime(path), "UTF-8", new FileInputStream(f));
        } catch (Exception e) { return null; }
    }

    private static String sha(InputStream in) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
        in.close();
        StringBuilder sb = new StringBuilder();
        for (byte b : md.digest()) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    private static String localSha(Context c, String path) {
        try {
            File f = new File(dir(c), path);
            if (f.isFile()) return sha(new FileInputStream(f));
            return sha(c.getAssets().open("www/" + path));
        } catch (Exception e) { return ""; }
    }

    /** Télécharge les pages modifiées. Retourne true si quelque chose a changé. Hors du fil principal. */
    static synchronized boolean check(Context c) {
        long now = System.currentTimeMillis();
        if (now - lastCheck < 5 * 60 * 1000L) return false;
        lastCheck = now;
        boolean changed = false;
        try {
            Auth.Res r = Auth.http("GET", BASE + "manifest.json?t=" + now, null, null, null, null, false);
            if (r.code != 200) return false;
            JSONObject m = new JSONObject(r.body);
            if (apkVersion(c) < m.optInt("minApk", 0)) return false;
            JSONObject files = m.getJSONObject("files");
            Iterator<String> it = files.keys();
            while (it.hasNext()) {
                String path = it.next(), want = files.getString(path);
                if (!safe(path) || want.equalsIgnoreCase(localSha(c, path))) continue;
                Auth.Res d = Auth.http("GET", BASE + encodePath(path) + "?v=" + want.substring(0, 12), null, null, null, null, true);
                if (d.code != 200) continue;
                byte[] bytes = Base64.decode(d.body, Base64.DEFAULT);
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                StringBuilder sb = new StringBuilder();
                for (byte b : md.digest(bytes)) sb.append(String.format("%02x", b));
                if (!sb.toString().equalsIgnoreCase(want)) continue;
                File f = new File(dir(c), path), tmp = new File(f.getPath() + ".tmp");
                File parent = f.getParentFile();
                if (parent != null) parent.mkdirs();
                FileOutputStream o = new FileOutputStream(tmp);
                o.write(bytes);
                o.close();
                if (tmp.renameTo(f)) changed = true;
            }
        } catch (Exception ignored) {}
        return changed;
    }

    private static String encodePath(String p) {
        StringBuilder sb = new StringBuilder();
        for (String seg : p.split("/")) {
            if (sb.length() > 0) sb.append('/');
            sb.append(android.net.Uri.encode(seg));
        }
        return sb.toString();
    }
}
