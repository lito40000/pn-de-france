package fr.nico.pnfrance;

import android.content.Context;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceResponse;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * Disk cache for the map (OpenFreeMap tiles, style, fonts, sprites) so the map keeps
 * working without network once an area has been viewed or downloaded.
 * Tiles and fonts: cache first. Styles and tile descriptions: network first, cache if offline.
 */
public class TileCache {
    private static final String HOST = "tiles.openfreemap.org";
    private static final Pattern IMMUTABLE = Pattern.compile(".*(/\\d+/\\d+/\\d+\\.(pbf|png|jpg|webp)|/fonts/.*\\.pbf|/sprites/.*)$");
    private final File dir;

    public TileCache(Context ctx) {
        dir = new File(ctx.getFilesDir(), "mapcache");
        dir.mkdirs();
    }

    public static boolean handles(String url) {
        return url != null && url.startsWith("https://" + HOST + "/");
    }

    private File fileFor(String url) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-1");
            byte[] h = md.digest(url.getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder();
            for (byte b : h) sb.append(String.format("%02x", b));
            String name = sb.toString();
            File sub = new File(dir, name.substring(0, 2));
            sub.mkdirs();
            return new File(sub, name);
        } catch (Exception e) {
            return new File(dir, String.valueOf(url.hashCode()));
        }
    }

    private static String mime(String url) {
        String u = url.split("\\?")[0];
        if (u.endsWith(".pbf")) return "application/x-protobuf";
        if (u.endsWith(".png")) return "image/png";
        if (u.endsWith(".jpg")) return "image/jpeg";
        if (u.endsWith(".webp")) return "image/webp";
        return "application/json";
    }

    private static WebResourceResponse respond(String url, byte[] data) {
        Map<String, String> h = new HashMap<>();
        h.put("Access-Control-Allow-Origin", "*");
        h.put("Cache-Control", "no-cache");
        return new WebResourceResponse(mime(url), null, 200, "OK", h, new ByteArrayInputStream(data));
    }

    private static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return out.toByteArray();
    }

    private byte[] download(String url) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(6000);
            c.setReadTimeout(15000);
            c.setRequestProperty("User-Agent", "PN-de-France/1.0 (Android)");
            if (c.getResponseCode() != 200) return null;
            return readAll(c.getInputStream());
        } catch (Exception e) {
            return null;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private void save(File f, byte[] data) {
        try {
            File tmp = new File(f.getPath() + ".tmp");
            FileOutputStream o = new FileOutputStream(tmp);
            o.write(data);
            o.close();
            tmp.renameTo(f);
        } catch (IOException ignored) {
        }
    }

    /** Called by the WebView for every request to the map server. */
    public WebResourceResponse intercept(String url) {
        File f = fileFor(url);
        boolean immutable = IMMUTABLE.matcher(url).matches();
        try {
            if (immutable && f.exists()) return respond(url, readAll(new FileInputStream(f)));
            byte[] data = download(url);
            if (data != null) {
                save(f, data);
                return respond(url, data);
            }
            if (f.exists()) return respond(url, readAll(new FileInputStream(f)));
        } catch (IOException ignored) {
        }
        return null; // let the WebView fail normally
    }

    // ---- JavaScript bridge (window.PNCache) ----

    @JavascriptInterface
    public boolean has(String url) {
        return fileFor(url).exists();
    }

    @JavascriptInterface
    public String sizeMb() {
        long[] t = {0, 0};
        walk(dir, t);
        return String.format(java.util.Locale.FRANCE, "%.0f|%d", t[0] / 1e6, t[1]);
    }

    private void walk(File d, long[] t) {
        File[] fs = d.listFiles();
        if (fs == null) return;
        for (File f : fs) {
            if (f.isDirectory()) walk(f, t);
            else { t[0] += f.length(); t[1]++; }
        }
    }

    @JavascriptInterface
    public void clear() {
        del(dir);
        dir.mkdirs();
    }

    private void del(File d) {
        File[] fs = d.listFiles();
        if (fs != null) for (File f : fs) { if (f.isDirectory()) del(f); f.delete(); }
    }
}
