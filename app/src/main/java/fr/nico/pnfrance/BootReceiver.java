package fr.nico.pnfrance;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Relance la veille des incidents après un redémarrage du téléphone ou une mise à jour de l'appli. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        try { IncidentService.start(c, true); } catch (Throwable ignored) {}
    }
}
