package fr.nico.pnfrance;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.HashSet;
import java.util.Set;

/**
 * Connexion Microsoft (compte SNCF) en OAuth 2.0 code + PKCE, appels Microsoft Graph,
 * et notifications des demandes de changement d'astreinte.
 */
public final class Auth {
    static final String SCOPES = "openid profile email offline_access User.Read Files.ReadWrite.All Mail.Send People.Read";
    static final String REDIRECT = "pnfrance://auth";
    static final String GRAPH = "https://graph.microsoft.com/";
    private static final int JOB_ID = 4242;

    private Auth() {}

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("astreinte", Context.MODE_PRIVATE); }

    private static String b64url(byte[] b) { return Base64.encodeToString(b, Base64.URL_SAFE | Base64.NO_PADDING | Base64.NO_WRAP); }

    private static String rnd(int n) { byte[] b = new byte[n]; new SecureRandom().nextBytes(b); return b64url(b); }

    private static String enc(String s) throws IOException { return URLEncoder.encode(s == null ? "" : s, "UTF-8"); }

    private static String tenant(Context c) { return prefs(c).getString("tenant", "organizations"); }

    static Uri authorizeUri(Context c, String clientId, String hint) throws Exception {
        String verifier = rnd(48), state = rnd(16);
        String challenge = b64url(MessageDigest.getInstance("SHA-256").digest(verifier.getBytes("US-ASCII")));
        prefs(c).edit().putString("client_id", clientId).putString("verifier", verifier).putString("state", state).apply();
        Uri.Builder u = Uri.parse("https://login.microsoftonline.com/" + tenant(c) + "/oauth2/v2.0/authorize").buildUpon()
                .appendQueryParameter("client_id", clientId)
                .appendQueryParameter("response_type", "code")
                .appendQueryParameter("redirect_uri", REDIRECT)
                .appendQueryParameter("response_mode", "query")
                .appendQueryParameter("scope", SCOPES)
                .appendQueryParameter("code_challenge", challenge)
                .appendQueryParameter("code_challenge_method", "S256")
                .appendQueryParameter("state", state)
                .appendQueryParameter("prompt", "select_account");
        if (hint != null && !hint.isEmpty()) {
            u.appendQueryParameter("login_hint", hint);
            int at = hint.indexOf('@');
            if (at > 0) u.appendQueryParameter("domain_hint", hint.substring(at + 1));
        }
        return u.build();
    }

    /** Échange le code reçu sur pnfrance://auth contre des jetons. Hors du fil principal. */
    static void exchangeCode(Context c, Uri data) throws Exception {
        String err = data.getQueryParameter("error");
        if (err != null) {
            String d = data.getQueryParameter("error_description");
            throw new Exception(d != null ? d : err);
        }
        SharedPreferences s = prefs(c);
        String state = data.getQueryParameter("state"), code = data.getQueryParameter("code");
        if (code == null || state == null || !state.equals(s.getString("state", ""))) throw new Exception("Réponse de connexion inattendue");
        tokenRequest(c, "client_id=" + enc(s.getString("client_id", "")) + "&grant_type=authorization_code&code=" + enc(code)
                + "&redirect_uri=" + enc(REDIRECT) + "&code_verifier=" + enc(s.getString("verifier", "")) + "&scope=" + enc(SCOPES));
        s.edit().remove("state").remove("verifier").apply();
    }

    private static void tokenRequest(Context c, String body) throws Exception {
        Res r = http("POST", "https://login.microsoftonline.com/" + tenant(c) + "/oauth2/v2.0/token", body,
                "application/x-www-form-urlencoded", null, null, false);
        JSONObject j = new JSONObject(r.body.isEmpty() ? "{}" : r.body);
        if (r.code >= 300 || !j.has("access_token")) throw new Exception(j.optString("error_description", j.optString("error", "Connexion refusée")));
        SharedPreferences.Editor e = prefs(c).edit()
                .putString("access", j.getString("access_token"))
                .putLong("exp", System.currentTimeMillis() + j.optLong("expires_in", 3600) * 1000L);
        if (j.has("refresh_token")) e.putString("refresh", j.getString("refresh_token"));
        e.apply();
    }

    /** Jeton d'accès valide (renouvelé si besoin). Hors du fil principal. */
    static synchronized String token(Context c, boolean force) throws Exception {
        SharedPreferences s = prefs(c);
        String access = s.getString("access", null);
        if (!force && access != null && s.getLong("exp", 0) - 120000 > System.currentTimeMillis()) return access;
        String rt = s.getString("refresh", null);
        if (rt == null) throw new Exception("Non connecté");
        tokenRequest(c, "client_id=" + enc(s.getString("client_id", "")) + "&grant_type=refresh_token&refresh_token=" + enc(rt) + "&scope=" + enc(SCOPES));
        return prefs(c).getString("access", null);
    }

    static boolean loggedIn(Context c) { return prefs(c).getString("refresh", null) != null; }

    static void logout(Context c) {
        prefs(c).edit().remove("access").remove("refresh").remove("exp").remove("email").apply();
        ((JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE)).cancel(JOB_ID);
    }

    static final class Res { int code; String body = ""; String etag = ""; }

    static Res http(String method, String url, String body, String type, String bearer, String ifMatch, boolean b64) throws IOException {
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        try {
            h.setInstanceFollowRedirects(false);
            h.setConnectTimeout(20000);
            h.setReadTimeout(90000);
            h.setRequestMethod(method);
            if (bearer != null) h.setRequestProperty("Authorization", "Bearer " + bearer);
            if (ifMatch != null && !ifMatch.isEmpty()) h.setRequestProperty("If-Match", ifMatch);
            h.setRequestProperty("Accept", "application/json");
            if (body != null && ("POST".equals(method) || "PUT".equals(method))) {
                byte[] d = body.getBytes("UTF-8");
                h.setDoOutput(true);
                h.setRequestProperty("Content-Type", type == null || type.isEmpty() ? "application/json" : type);
                h.setFixedLengthStreamingMode(d.length);
                OutputStream o = h.getOutputStream();
                o.write(d);
                o.close();
            }
            int code = h.getResponseCode();
            String loc = h.getHeaderField("Location");
            if (code >= 300 && code < 400 && loc != null) return http("GET", loc, null, null, null, null, b64);
            InputStream in = code >= 400 ? h.getErrorStream() : h.getInputStream();
            byte[] bytes = in == null ? new byte[0] : readAll(in);
            Res r = new Res();
            r.code = code;
            String et = h.getHeaderField("ETag");
            r.etag = et == null ? "" : et;
            r.body = (b64 && code < 300) ? Base64.encodeToString(bytes, Base64.NO_WRAP) : new String(bytes, "UTF-8");
            return r;
        } finally {
            h.disconnect();
        }
    }

    private static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return out.toByteArray();
    }

    /** Appel Microsoft Graph (jeton ajouté, renouvelé une fois en cas de 401). */
    static Res call(Context c, String method, String url, String body, String type, String ifMatch, boolean b64) throws Exception {
        boolean graph = url.startsWith(GRAPH);
        Res r = http(method, url, body, type, graph ? token(c, false) : null, ifMatch, b64);
        if (graph && r.code == 401) r = http(method, url, body, type, token(c, true), ifMatch, b64);
        return r;
    }

    static void notify(Context c, int id, String title, String text) {
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel("astreinte", "Changements d'astreinte", NotificationManager.IMPORTANCE_HIGH));
        }
        Intent i = new Intent(c, MainActivity.class).putExtra("open", "astreinte")
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(c, id, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, "astreinte") : new Notification.Builder(c);
        b.setSmallIcon(R.drawable.ic_notif).setContentTitle(title).setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text)).setAutoCancel(true).setContentIntent(pi);
        try { nm.notify(id, b.build()); } catch (SecurityException ignored) {}
    }

    static void schedule(Context c) {
        JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        if (js.getPendingJob(JOB_ID) != null) return;
        js.schedule(new JobInfo.Builder(JOB_ID, new ComponentName(c, AstreinteJob.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPeriodic(15 * 60 * 1000L)
                .setPersisted(true)
                .build());
    }

    static void markSeen(Context c, String csv) {
        SharedPreferences s = prefs(c);
        Set<String> seen = new HashSet<>(s.getStringSet("seen", new HashSet<String>()));
        for (String k : csv.split(",")) if (!k.isEmpty()) seen.add(k);
        s.edit().putStringSet("seen", seen).apply();
    }

    /** Lit le fichier partagé des demandes et notifie les nouveautés. Hors du fil principal. */
    static void check(Context c) throws Exception {
        SharedPreferences s = prefs(c);
        String d = s.getString("storeDrive", null), id = s.getString("storeId", null), me = s.getString("email", "");
        if (d == null || id == null || me.isEmpty() || !loggedIn(c)) return;
        Res r = call(c, "GET", GRAPH + "v1.0/drives/" + d + "/items/" + id + "/content", null, null, null, false);
        if (r.code >= 300) return;
        JSONArray a = new JSONObject(r.body).optJSONArray("requests");
        if (a == null) return;
        Set<String> seen = new HashSet<>(s.getStringSet("seen", new HashSet<String>()));
        for (int k = 0; k < a.length(); k++) {
            JSONObject q = a.getJSONObject(k);
            String st = q.optString("status"), qid = q.optString("id"), key = qid + ":" + st;
            if (seen.contains(key)) continue;
            seen.add(key);
            String dates = q.optString("dateA") + (q.optString("dateB").isEmpty() ? "" : " ⇄ " + q.optString("dateB"));
            if ("en_attente".equals(st) && me.equalsIgnoreCase(q.optString("toEmail"))) {
                notify(c, key.hashCode(), "Demande de changement d'astreinte",
                        q.optString("fromName") + " vous sollicite pour l'astreinte du " + dates + ".\nMotif : " + q.optString("motif"));
            } else if (("acceptee".equals(st) || "refusee".equals(st)) && me.equalsIgnoreCase(q.optString("fromEmail"))) {
                notify(c, key.hashCode(), "Astreinte du " + dates,
                        q.optString("toName") + ("acceptee".equals(st) ? " a accepté : le Planning 2027 est mis à jour." : " a refusé votre demande."));
            }
        }
        s.edit().putStringSet("seen", seen).apply();
    }
}
