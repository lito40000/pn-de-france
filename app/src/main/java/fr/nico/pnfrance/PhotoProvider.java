package fr.nico.pnfrance;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;

import java.io.File;
import java.io.FileNotFoundException;

/** Donne à l'appareil photo un fichier où enregistrer la photo d'un incident (cache/photos/…). */
public class PhotoProvider extends ContentProvider {
    static final String AUTH = "fr.nico.pnfrance.photos";

    static File dir(android.content.Context c) { return dir(c, "photos"); }

    static File dir(android.content.Context c, String sub) { File d = new File(c.getCacheDir(), sub); d.mkdirs(); return d; }

    /** content://…/photos/nom.jpg ou content://…/apk/nom.apk */
    static Uri uriFor(File f) { return Uri.parse("content://" + AUTH + "/" + f.getParentFile().getName() + "/" + f.getName()); }

    private static String sub(Uri uri) {
        java.util.List<String> seg = uri.getPathSegments();
        return seg.size() >= 2 && "apk".equals(seg.get(0)) ? "apk" : "photos";
    }

    @Override public boolean onCreate() { return true; }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        String name = uri.getLastPathSegment();
        if (name == null || name.contains("/") || name.contains("..")) throw new FileNotFoundException();
        File f = new File(dir(getContext(), sub(uri)), name);
        int m = mode.contains("w") ? ParcelFileDescriptor.MODE_READ_WRITE | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE
                : ParcelFileDescriptor.MODE_READ_ONLY;
        return ParcelFileDescriptor.open(f, m);
    }

    @Override public String getType(Uri uri) { return "apk".equals(sub(uri)) ? "application/vnd.android.package-archive" : "image/jpeg"; }
    @Override public Cursor query(Uri u, String[] p, String s, String[] a, String o) { return null; }
    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] a) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}
