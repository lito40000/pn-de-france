package fr.nico.pnfrance;

import android.app.job.JobParameters;
import android.app.job.JobService;

/** Vérifie toutes les 15 minutes les demandes de changement d'astreinte et affiche une notification. */
public class AstreinteJob extends JobService {
    @Override
    public boolean onStartJob(JobParameters params) {
        new Thread(() -> {
            try { Auth.check(getApplicationContext()); } catch (Exception ignored) {}
            jobFinished(params, false);
        }).start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) { return true; }
}
