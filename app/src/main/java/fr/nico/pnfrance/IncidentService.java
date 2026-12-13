package fr.nico.pnfrance;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * Alertes incidents de l'équipe.
 * Reste branché en permanence sur le canal de l'équipe (ntfy.sh, sujet secret tiré du code d'équipe) ;
 * chaque signalement arrive chiffré (AES-GCM, clé tirée du code d'équipe), est déchiffré ici et affiché en notification.
 * Sans le code d'équipe, personne ne peut lire ni envoyer d'incident.
 */
public class IncidentService extends Service {
    static final String PREFS = "incidents";
    static final String CH_ALERT = "incidents", CH_RUN = "incidents_service";
    static final String NTFY = "https://ntfy.sh/";
    private static final int ID_RUN = 4100;

    private volatile boolean running = false;
    private Thread worker;
    private volatile HttpURLConnection conn;

    // ---------- configuration (depuis la page, via MainActivity) ----------

    static void configure(Context c, String topic, String keyB64, String device) {
        prefs(c).edit().putString("topic", topic).putString("key", keyB64).putString("dev", device).apply();
        start(c);
    }

    static void disable(Context c) {
        prefs(c).edit().remove("topic").remove("key").apply();
        c.stopService(new Intent(c, IncidentService.class));
    }

    static boolean configured(Context c) {
        SharedPreferences p = prefs(c);
        return p.getString("topic", null) != null && p.getString("key", null) != null;
    }

    /** Depuis l'appli ouverte : démarrage simple (aucun délai imposé par Android). */
    static void start(Context c) { start(c, false); }

    /** background = true : démarrage du téléphone / mise à jour de l'appli (Android impose alors le premier plan). */
    static void start(Context c, boolean background) {
        if (!configured(c)) return;
        Intent i = new Intent(c, IncidentService.class);
        try {
            if (background && Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
        } catch (Throwable e) {
            try { if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); } catch (Throwable ignored) {}
        }
    }

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences(PREFS, MODE_PRIVATE); }

    /** Incidents reçus (les plus récents d'abord), pour la carte. */
    static String list(Context c) { return prefs(c).getString("list", "[]"); }

    static void channels(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        NotificationChannel a = new NotificationChannel(CH_ALERT, "Incidents signalés", NotificationManager.IMPORTANCE_HIGH);
        a.setDescription("Caténaire, voie, SE, arbre tombé… signalés par l'équipe");
        a.enableVibration(true);
        a.setVibrationPattern(new long[]{0, 400, 200, 400, 200, 700});
        nm.createNotificationChannel(a);
        NotificationChannel r = new NotificationChannel(CH_RUN, "Veille des incidents", NotificationManager.IMPORTANCE_MIN);
        r.setDescription("Garde l'appli à l'écoute des incidents");
        r.setShowBadge(false);
        nm.createNotificationChannel(r);
    }

    // ---------- service ----------

    @Override public IBinder onBind(Intent i) { return null; }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        channels(this);
        Notification n = builder(CH_RUN)
                .setContentTitle("Alertes incidents actives")
                .setContentText("Tu seras prévenu dès qu'un incident est signalé")
                .setSmallIcon(android.R.drawable.stat_sys_warning)
                .setOngoing(true)
                .setContentIntent(openApp(null, 0))
                .build();
        try {
            if (Build.VERSION.SDK_INT >= 34) startForeground(ID_RUN, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            else startForeground(ID_RUN, n);
        } catch (Throwable e) {
            // pas de premier plan possible : on écoute quand même tant que l'appli vit (pas de plantage)
        }
        if (!configured(this)) { stopSelf(); return START_NOT_STICKY; }
        if (!running) {
            running = true;
            worker = new Thread(this::loop, "incidents");
            worker.start();
        }
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        HttpURLConnection c = conn;
        if (c != null) try { c.disconnect(); } catch (Exception ignored) {}
        if (worker != null) worker.interrupt();
        super.onDestroy();
    }

    private Notification.Builder builder(String ch) {
        return Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, ch) : new Notification.Builder(this);
    }

    private PendingIntent openApp(String incidentId, int req) {
        Intent i = new Intent(this, MainActivity.class);
        i.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (incidentId != null) i.putExtra("incident", incidentId);
        return PendingIntent.getActivity(this, req, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Écoute du canal : flux continu ; on se reconnecte tout seul (réseau coupé, tunnel…). */
    private void loop() {
        long wait = 2000;
        while (running) {
            SharedPreferences p = prefs(this);
            String topic = p.getString("topic", null);
            if (topic == null) break;
            String since = p.getString("since", "12h");
            try {
                URL u = new URL(NTFY + topic + "/json?since=" + since);
                HttpURLConnection c = (HttpURLConnection) u.openConnection();
                conn = c;
                c.setConnectTimeout(15000);
                c.setReadTimeout(120000);      // ntfy envoie un « keepalive » toutes les 45 s
                c.setRequestProperty("User-Agent", "PN-de-France");
                BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8));
                wait = 2000;
                String line;
                while (running && (line = r.readLine()) != null) {
                    try { handle(new JSONObject(line)); } catch (Exception ignored) {}
                }
                r.close();
            } catch (Exception ignored) {
            } finally {
                HttpURLConnection c = conn;
                if (c != null) try { c.disconnect(); } catch (Exception ignored) {}
            }
            if (!running) break;
            try { Thread.sleep(wait); } catch (InterruptedException e) { break; }
            wait = Math.min(wait * 2, 60000);
        }
    }

    private void handle(JSONObject m) throws Exception {
        if (!"message".equals(m.optString("event"))) return;
        String id = m.optString("id");
        SharedPreferences p = prefs(this);
        if (!id.isEmpty()) p.edit().putString("since", id).apply();
        JSONObject inc = decrypt(m.optString("message"), p.getString("key", null));
        if (inc == null) return;
        long msgTime = m.optLong("time", 0) * 1000;
        if (!inc.has("at")) inc.put("at", msgTime);
        store(inc);
        boolean mine = inc.optString("dev").equals(p.getString("dev", "?"));
        boolean old = System.currentTimeMillis() - inc.optLong("at", msgTime) > 6 * 3600 * 1000L;
        if (!mine && !old) notifyIncident(inc);
    }

    static JSONObject decrypt(String body, String keyB64) {
        try {
            if (keyB64 == null || body == null || !body.startsWith("pnfr1:")) return null;
            String[] parts = body.substring(6).split("\\.");
            byte[] iv = Base64.decode(parts[0], Base64.DEFAULT), ct = Base64.decode(parts[1], Base64.DEFAULT);
            Cipher ci = Cipher.getInstance("AES/GCM/NoPadding");
            ci.init(Cipher.DECRYPT_MODE, new SecretKeySpec(Base64.decode(keyB64, Base64.DEFAULT), "AES"), new GCMParameterSpec(128, iv));
            return new JSONObject(new String(ci.doFinal(ct), StandardCharsets.UTF_8));
        } catch (Exception e) {
            return null;
        }
    }

    /** Garde les 150 derniers signalements (un même incident = même « id » : la dernière version gagne). */
    private synchronized void store(JSONObject inc) {
        try {
            SharedPreferences p = prefs(this);
            JSONArray old = new JSONArray(p.getString("list", "[]")), now = new JSONArray();
            now.put(inc);
            String key = inc.optString("id");
            for (int i = 0; i < old.length() && now.length() < 150; i++) {
                JSONObject o = old.optJSONObject(i);
                if (o == null || key.equals(o.optString("id"))) continue;
                now.put(o);
            }
            p.edit().putString("list", now.toString()).apply();
        } catch (Exception ignored) {}
    }

    /** Photo de l'incident (pièce jointe chiffrée : iv sur 12 octets puis données). */
    private android.graphics.Bitmap photo(String url) {
        if (url == null || !url.startsWith("https://")) return null;
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(10000);
            c.setReadTimeout(20000);
            if (c.getResponseCode() != 200) return null;
            java.io.InputStream in = c.getInputStream();
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int k;
            while ((k = in.read(buf)) > 0 && out.size() < 8 * 1024 * 1024) out.write(buf, 0, k);
            in.close();
            byte[] all = out.toByteArray();
            if (all.length < 30) return null;
            Cipher ci = Cipher.getInstance("AES/GCM/NoPadding");
            ci.init(Cipher.DECRYPT_MODE, new SecretKeySpec(Base64.decode(prefs(this).getString("key", ""), Base64.DEFAULT), "AES"),
                    new GCMParameterSpec(128, java.util.Arrays.copyOfRange(all, 0, 12)));
            byte[] jpg = ci.doFinal(all, 12, all.length - 12);
            android.graphics.BitmapFactory.Options o = new android.graphics.BitmapFactory.Options();
            o.inSampleSize = 2;
            return android.graphics.BitmapFactory.decodeByteArray(jpg, 0, jpg.length, o);
        } catch (Throwable e) {
            return null;
        }
    }

    static String typeName(String t) {
        switch (t == null ? "" : t) {
            case "catenaire": return "Caténaire";
            case "voie": return "Voie";
            case "se": return "SE";
            case "arbre": return "Arbre(s) tombé(s)";
            default: return "Incident";
        }
    }

    private void notifyIncident(JSONObject inc) {
        boolean closed = "closed".equals(inc.optString("st"));
        String where = "";
        if (!inc.optString("line").isEmpty()) where += "Ligne " + inc.optString("line");
        if (!inc.optString("pk").isEmpty()) where += (where.isEmpty() ? "" : " · ") + "PK " + inc.optString("pk");
        if (!inc.optString("place").isEmpty()) where += (where.isEmpty() ? "" : " · ") + inc.optString("place");
        String title = !inc.optString("title").isEmpty() ? inc.optString("title")     // ex. vigilance météo
                : (closed ? "✅ Levé : " : "⚠️ Incident ") + typeName(inc.optString("t")) + (where.isEmpty() ? "" : " — " + where);
        String text = inc.optString("c");
        String by = inc.optString("by");
        String body = (text.isEmpty() ? (closed ? "Incident terminé" : "Touchez pour voir l'endroit sur la carte") : text) + (by.isEmpty() ? "" : "\n— " + by);
        int nid = 5000 + (inc.optString("id").hashCode() & 0xfff);
        android.graphics.Bitmap pic = closed ? null : photo(inc.optString("ph"));
        Notification.Style style = pic != null
                ? new Notification.BigPictureStyle().bigPicture(pic).setSummaryText(body)
                : new Notification.BigTextStyle().bigText(body);
        Notification.Builder nb = builder(CH_ALERT);
        if (pic != null) nb.setLargeIcon(pic);
        Notification n = nb
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(style)
                .setSmallIcon(android.R.drawable.stat_sys_warning)
                .setAutoCancel(true)
                .setCategory(Notification.CATEGORY_ALARM)
                .setPriority(Notification.PRIORITY_HIGH)
                .setDefaults(Notification.DEFAULT_ALL)
                .setContentIntent(openApp(inc.optString("id"), nid))
                .build();
        try { getSystemService(NotificationManager.class).notify(nid, n); } catch (Exception ignored) {}
    }
}
