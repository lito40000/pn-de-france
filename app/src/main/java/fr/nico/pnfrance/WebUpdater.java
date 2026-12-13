package fr.nico.pnfrance;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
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
    static final String API = "https://api.github.com/repos/lito40000/pn-de-france-web/contents/www/";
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

    private static String pathOf(String url) {
        if (!url.startsWith(PREFIX)) return null;
        String path = url.substring(PREFIX.length()).split("[?#]")[0];
        return safe(path) ? path : null;
    }

    /** Fichier téléchargé correspondant à une adresse file:///android_asset/www/…, ou null. */
    static File file(Context c, String url) {
        String path = pathOf(url);
        if (path == null) return null;
        File f = new File(dir(c), path);
        return f.isFile() ? f : null;
    }

    static String readText(File f) {
        try {
            FileInputStream in = new FileInputStream(f);
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            in.close();
            return out.toString("UTF-8");
        } catch (Exception e) { return null; }
    }

    static String info(Context c) {
        SharedPreferences p = prefs(c);
        return "APK " + apkVersion(c) + " · pages " + p.getString("updated", "d'origine") + " · vérif. " + p.getString("status", "—");
    }

    /** Lit un fichier du dépôt public. Le manifeste passe par l'API GitHub (jamais en cache) ;
     *  les fichiers par raw.githubusercontent (pas de limite de 60 appels/heure), l'API en secours.
     *  Un fichier périmé est de toute façon rejeté par le contrôle d'empreinte. */
    private static byte[] fetch(String path) {
        boolean manifest = path.equals("manifest.json");
        String api = API + path + "?ref=main", raw = BASE + path + "?t=" + System.currentTimeMillis();
        String[][] tries = manifest
                ? new String[][]{{api, "application/vnd.github.raw"}, {raw, "*/*"}}
                : new String[][]{{raw, "*/*"}, {api, "application/vnd.github.raw"}};
        for (String[] t : tries) {
            try {
                java.net.HttpURLConnection h = (java.net.HttpURLConnection) new java.net.URL(t[0]).openConnection();
                h.setConnectTimeout(15000);
                h.setReadTimeout(30000);
                h.setRequestProperty("Accept", t[1]);
                h.setRequestProperty("User-Agent", "PN-de-France-Android");
                h.setRequestProperty("Cache-Control", "no-cache");
                h.setUseCaches(false);
                if (h.getResponseCode() == 200) {
                    InputStream in = h.getInputStream();
                    java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
                    byte[] buf = new byte[16384];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    in.close();
                    h.disconnect();
                    return out.toByteArray();
                }
                h.disconnect();
            } catch (Exception ignored) {}
        }
        return null;
    }

    /** Sert la version téléchargée d'une page si elle existe. */
    static WebResourceResponse intercept(Context c, String url) {
        String path = pathOf(url);
        if (path == null) return null;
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

    /** Grosses données (bornes PK) : téléchargées en second, sans faire attendre le reste. */
    private static boolean heavy(String path) { return path.startsWith("pk/") || path.equals("pk.js"); }

    /** Télécharge et vérifie un fichier ; true s'il a été remplacé. */
    private static boolean get(Context c, String path, String want) {
        try {
            if (!safe(path) || want.equalsIgnoreCase(localSha(c, path))) return false;
            byte[] bytes = fetch(encodePath(path));
            if (bytes == null) return false;
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            StringBuilder sb = new StringBuilder();
            for (byte b : md.digest(bytes)) sb.append(String.format("%02x", b));
            if (!sb.toString().equalsIgnoreCase(want)) return false;
            File f = new File(dir(c), path), tmp = new File(f.getPath() + "." + Thread.currentThread().getId() + ".tmp");
            File parent = f.getParentFile();
            if (parent != null) parent.mkdirs();
            FileOutputStream o = new FileOutputStream(tmp);
            o.write(bytes);
            o.close();
            return tmp.renameTo(f);
        } catch (Exception e) { return false; }
    }

    /** Télécharge une liste de fichiers, 6 à la fois. */
    private static boolean getAll(Context c, java.util.List<String[]> list) {
        if (list.isEmpty()) return false;
        java.util.concurrent.ExecutorService pool = java.util.concurrent.Executors.newFixedThreadPool(6);
        java.util.List<java.util.concurrent.Future<Boolean>> res = new java.util.ArrayList<>();
        for (String[] f : list) res.add(pool.submit(() -> get(c, f[0], f[1])));
        boolean changed = false;
        for (java.util.concurrent.Future<Boolean> r : res) { try { changed |= r.get(); } catch (Exception ignored) {} }
        pool.shutdown();
        return changed;
    }

    /** Ancienne signature (sans annonce intermédiaire). */
    static boolean check(Context c) { return check(c, null); }

    /**
     * Télécharge les pages modifiées, en deux temps : d'abord les pages et les petites données
     * (onReady est alors appelé tout de suite pour proposer la mise à jour), puis les bornes PK, en arrière-plan.
     * Retourne true si quelque chose a changé. Hors du fil principal.
     */
    static synchronized boolean check(Context c, Runnable onReady) {
        long now = System.currentTimeMillis();
        if (now - lastCheck < 60 * 1000L) return false;
        lastCheck = now;
        boolean changed = false;
        try {
            byte[] mb = fetch("manifest.json");
            if (mb == null) { status(c, "pas de réseau"); return false; }
            JSONObject m = new JSONObject(new String(mb, "UTF-8"));
            if (apkVersion(c) < m.optInt("minApk", 0)) { status(c, "APK trop ancienne"); return false; }
            JSONObject files = m.getJSONObject("files");
            java.util.List<String[]> light = new java.util.ArrayList<>(), big = new java.util.ArrayList<>();
            Iterator<String> it = files.keys();
            while (it.hasNext()) {
                String path = it.next();
                (heavy(path) ? big : light).add(new String[]{path, files.getString(path)});
            }
            status(c, "téléchargement");
            if (getAll(c, light)) {
                changed = true;
                prefs(c).edit().putString("updated", m.optString("updated", "")).apply();
                if (onReady != null) onReady.run();
            }
            if (getAll(c, big)) {
                prefs(c).edit().putString("updated", m.optString("updated", "")).apply();
                if (!changed && onReady != null) onReady.run();
                changed = true;
            }
            status(c, "ok");
        } catch (Exception ignored) {}
        return changed;
    }

    private static void status(Context c, String st) {
        prefs(c).edit().putString("status", st + " " + new java.text.SimpleDateFormat("dd/MM HH:mm", java.util.Locale.FRANCE).format(new java.util.Date())).apply();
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
