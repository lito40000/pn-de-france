package fr.nico.pnfrance;

import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Préchargement des photos Imajnet : quand Imajnet demande une photo, on devine l'adresse des photos suivantes
 * (même adresse, un seul numéro qui avance d'un pas régulier) et on les télécharge en avance, en parallèle.
 * Quand on avance, la photo est déjà là : plus d'attente. Si les adresses ne suivent aucun motif, rien n'est fait.
 */
final class ImajPrefetch {
    static final class Item {
        final byte[] data; final String mime, enc; final int code; final Map<String, String> headers;
        Item(byte[] d, String m, String e, int c, Map<String, String> h) { data = d; mime = m; enc = e; code = c; headers = h; }
    }

    private static final Pattern NUM = Pattern.compile("\\d+");
    private static final Pattern SKIP = Pattern.compile("\\.(js|css|html?|woff2?|ttf|svg|ico|json)(\\?|$)", Pattern.CASE_INSENSITIVE);
    private static final int AHEAD = 8;                 // photos préchargées devant
    private static final long MAX_BYTES = 80L << 20;    // 80 Mo de photos en mémoire au plus

    private final ExecutorService pool = Executors.newFixedThreadPool(6);
    private final Map<String, Future<Item>> pending = new ConcurrentHashMap<>();
    private final LinkedHashMap<String, Item> cache = new LinkedHashMap<>(64, .75f, true);
    private long bytes = 0;
    private final ArrayDeque<String> recent = new ArrayDeque<>();
    volatile int hits = 0, fetched = 0;
    volatile Runnable onHit;

    WebResourceResponse intercept(WebResourceRequest req) {
        try {
            if (!"GET".equalsIgnoreCase(req.getMethod())) return null;
            String url = req.getUrl().toString();
            String host = req.getUrl().getHost();
            if (host == null || !url.startsWith("https://") || SKIP.matcher(req.getUrl().getPath() == null ? "" : req.getUrl().getPath()).find()) return null;
            Item it;
            synchronized (cache) { it = cache.remove(url); if (it != null) bytes -= it.data.length; }
            if (it == null) {
                Future<Item> f = pending.get(url);
                if (f != null) {
                    try { it = f.get(6, TimeUnit.SECONDS); } catch (Exception ignored) {}
                    if (it != null) synchronized (cache) { if (cache.remove(url) != null) bytes -= it.data.length; }
                }
            }
            learn(url, req.getRequestHeaders());
            if (it == null) return null;
            hits++;
            Runnable r = onHit; if (r != null) r.run();
            return new WebResourceResponse(it.mime, it.enc, it.code, "OK", it.headers, new ByteArrayInputStream(it.data));
        } catch (Throwable t) {
            return null;
        }
    }

    /** Compare l'adresse avec les précédentes : un seul numéro différent = on a trouvé le pas d'une photo à l'autre. */
    private void learn(String url, Map<String, String> reqHeaders) {
        List<String> preds = new ArrayList<>();
        synchronized (recent) {
            String[] a = split(url);
            for (String old : recent) {
                if (old.equals(url)) continue;
                String[] b = split(old);
                if (a.length != b.length) continue;
                int diff = -1; boolean ok = true;
                for (int i = 0; i < a.length && ok; i++) {
                    if (a[i].equals(b[i])) continue;
                    if (i % 2 == 0 || diff >= 0) ok = false; else diff = i;   // impairs = numéros
                }
                if (!ok || diff < 0 || a[diff].length() > 18 || b[diff].length() > 18) continue;
                long va = Long.parseLong(a[diff]), vb = Long.parseLong(b[diff]);
                long d = va - vb;
                if (d == 0 || Math.abs(d) > 64) continue;
                for (int k = 1; k <= AHEAD; k++) {
                    long v = va + d * k;
                    if (v < 0) break;
                    String[] c = a.clone();
                    String s = Long.toString(v);
                    while (s.length() < a[diff].length()) s = "0" + s;   // garde les zéros de tête
                    c[diff] = s;
                    preds.add(String.join("", c));
                }
                break;
            }
            recent.remove(url);
            recent.addFirst(url);
            while (recent.size() > 40) recent.removeLast();
        }
        if (preds.isEmpty()) return;
        Map<String, String> h = new HashMap<>(reqHeaders == null ? new HashMap<>() : reqHeaders);
        for (String p : preds) {
            synchronized (cache) { if (cache.containsKey(p)) continue; }
            if (pending.containsKey(p)) continue;
            if (pending.size() >= 24) break;          // pas d'emballement (ex. tuiles de carte)
            pending.put(p, pool.submit(() -> fetch(p, h)));
        }
    }

    private static String[] split(String u) {
        List<String> parts = new ArrayList<>();
        Matcher m = NUM.matcher(u);
        int last = 0;
        while (m.find()) { parts.add(u.substring(last, m.start())); parts.add(m.group()); last = m.end(); }
        parts.add(u.substring(last));
        return parts.toArray(new String[0]);
    }

    private Item fetch(String url, Map<String, String> h) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(8000);
            c.setReadTimeout(15000);
            for (Map.Entry<String, String> e : h.entrySet()) {
                String k = e.getKey();
                if (k == null || k.equalsIgnoreCase("Range") || k.equalsIgnoreCase("Accept-Encoding")) continue;
                c.setRequestProperty(k, e.getValue());
            }
            String ck = CookieManager.getInstance().getCookie(url);
            if (ck != null) c.setRequestProperty("Cookie", ck);
            int code = c.getResponseCode();
            String ct = c.getContentType();
            if (code != 200 || ct == null) return null;
            String low = ct.toLowerCase();
            if (!(low.startsWith("image/") || low.startsWith("application/octet-stream") || low.startsWith("binary/"))) return null;
            InputStream in = c.getInputStream();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[32768];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            in.close();
            Map<String, String> rh = new HashMap<>();
            for (Map.Entry<String, List<String>> e : c.getHeaderFields().entrySet()) {
                if (e.getKey() == null || e.getValue() == null || e.getValue().isEmpty()) continue;
                String k = e.getKey();
                if (k.equalsIgnoreCase("Content-Encoding") || k.equalsIgnoreCase("Content-Length") || k.equalsIgnoreCase("Transfer-Encoding") || k.equalsIgnoreCase("Set-Cookie")) continue;
                rh.put(k, e.getValue().get(0));
            }
            String mime = ct.split(";")[0].trim();
            Item it = new Item(out.toByteArray(), mime, null, 200, rh);
            synchronized (cache) {
                cache.put(url, it);
                bytes += it.data.length;
                Iterator<Map.Entry<String, Item>> i = cache.entrySet().iterator();
                while (bytes > MAX_BYTES && i.hasNext()) { bytes -= i.next().getValue().data.length; i.remove(); }
            }
            fetched++;
            return it;
        } catch (Throwable t) {
            return null;
        } finally {
            pending.remove(url);
            if (c != null) c.disconnect();
        }
    }
}
