package tw.qel.qelapp;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;

/** 關掉 App 時：每 15 分鐘（Android 的最短間隔）問一次 Hub 有沒有新通知。 */
public class FeedJob extends JobService {
    static final int ID = 47001;

    static void schedule(Context ctx) {
        JobScheduler js = ctx.getSystemService(JobScheduler.class);
        if (js == null || js.getPendingJob(ID) != null) return;
        JobInfo job = new JobInfo.Builder(ID, new ComponentName(ctx, FeedJob.class))
                .setPeriodic(15 * 60 * 1000L)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPersisted(true)
                .build();
        try {
            js.schedule(job);
        } catch (RuntimeException ignored) {
        }
    }

    static void cancel(Context ctx) {
        JobScheduler js = ctx.getSystemService(JobScheduler.class);
        if (js != null) js.cancel(ID);
    }

    @Override
    public boolean onStartJob(final JobParameters params) {
        new Thread(() -> {
            Store s = new Store(getApplicationContext());
            if (System.currentTimeMillis() - s.p.getLong("polled", 0) < 60_000L) {   // App 開著、剛拿過
                jobFinished(params, false);
                return;
            }
            String base = Notifier.reachable(s);
            if (base != null) Notifier.poll(getApplicationContext(), base);
            jobFinished(params, false);
        }, "qel-feed").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return false;
    }
}
