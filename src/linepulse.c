#define _POSIX_C_SOURCE 200809L
#ifdef __QNXNTO__
#define _QNX_SOURCE 1
#include <sys/neutrino.h>
#define SOURCE "qnx-pulse"
#else
#define SOURCE "host-posix"
#endif

#include <errno.h>
#include <inttypes.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define MS_NS INT64_C(1000000)
#define SEC_NS INT64_C(1000000000)

static int64_t to_ns(struct timespec t) { return (int64_t)t.tv_sec * SEC_NS + t.tv_nsec; }
static struct timespec from_ns(int64_t ns) {
    return (struct timespec) {.tv_sec=(time_t)(ns / SEC_NS), .tv_nsec=(long)(ns % SEC_NS)};
}
static int64_t now(void) {
    struct timespec t;
    return clock_gettime(CLOCK_MONOTONIC, &t) == 0 ? to_ns(t) : -1;
}
static int stall_ms(long ms) {
    struct timespec left = from_ns(ms * MS_NS);
    while (nanosleep(&left, &left) != 0) if (errno != EINTR) return -1;
    return 0;
}
static int fail(const char *message) { perror(message); return 1; }
static long integer(const char *s, long min, long max) {
    char *end = NULL;
    errno = 0;
    long n = strtol(s, &end, 10);
    return errno || !*s || *end || n < min || n > max ? -1 : n;
}
#ifdef __QNXNTO__
enum { TIMER_CODE = _PULSE_CODE_MINAVAIL };
static int arm(timer_t timer, int64_t target) {
    const struct itimerspec spec = {.it_interval={0, 0}, .it_value=from_ns(target)};
    return timer_settime(timer, TIMER_ABSTIME, &spec, NULL);
}
static int wait_ready(int chid) {
    struct _pulse pulse;
    for (;;) {
        if (MsgReceivePulse(chid, &pulse, sizeof pulse, NULL) < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        if (pulse.code == TIMER_CODE) return 0;
    }
}
#else
static int wait_until(int64_t target) {
    for (;;) {
        const int64_t t = now();
        if (t < 0) return -1;
        if (t >= target) return 0;
        struct timespec delay = from_ns(target - t);
        if (nanosleep(&delay, NULL) == 0) return 0;
        if (errno != EINTR) return -1;
    }
}
#endif

static void usage(FILE *f) {
    fputs("linepulse [--run baseline|stall] [--period-ms 20] [--samples 90] "
          "[--threshold-ms 8] [--stall-ms 115]\nCSV goes to stdout. Timing mode: " SOURCE "\n", f);
}
int main(int argc, char **argv) {
    long period_ms=20, samples=90, threshold_ms=8, stall_duration_ms=115;
    const char *run="baseline";
    for (int i=1;i<argc;i++) {
        const char *arg = argv[i];
        if (strcmp(arg, "--help") == 0) { usage(stdout); return 0; }
        if (i + 1 >= argc) { usage(stderr); return 2; }
        const char *value = argv[++i];
        if (strcmp(arg, "--run") == 0 && (!strcmp(value, "baseline") || !strcmp(value, "stall"))) run = value;
        else if (!strcmp(arg, "--period-ms")) period_ms = integer(value, 5, 1000);
        else if (!strcmp(arg, "--samples")) samples = integer(value, 6, 100000);
        else if (!strcmp(arg, "--threshold-ms")) threshold_ms = integer(value, 1, 10000);
        else if (!strcmp(arg, "--stall-ms")) stall_duration_ms = integer(value, 1, 10000);
        else { usage(stderr); return 2; }
    }
    if (period_ms < 0 || samples < 0 || threshold_ms < 0 || stall_duration_ms < 0) {
        usage(stderr); return 2;
    }

    /* Preallocate: no allocations or writes to disk in the sampling loop. */
    struct row { int64_t seq, target, actual, skipped; int injected; };
    struct row *rows = calloc((size_t)samples, sizeof *rows);
    if (!rows) return fail("calloc");
    int result = 1;
#ifdef __QNXNTO__
    int chid=-1, coid=-1, timer_ready=0;
    timer_t timer;
    struct sigevent event;
    chid = ChannelCreate(0);
    if (chid < 0) { fail("ChannelCreate"); goto done; }
    coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid < 0) { fail("ConnectAttach"); goto done; }
    SIGEV_PULSE_INIT(&event, coid, SIGEV_PULSE_PRIO_INHERIT, TIMER_CODE, 0);
    if (timer_create(CLOCK_MONOTONIC, &event, &timer) < 0) { fail("timer_create"); goto done; }
    timer_ready=1;
#endif
    const int64_t origin = now(), period = period_ms * MS_NS;
    if (origin < 0) { fail("clock_gettime"); goto done; }
    int64_t seq=1, target=origin+period;
    for (long i=0; i<samples; i++) {
        const int inject = strcmp(run, "stall") == 0 && i == samples/3;
#ifdef __QNXNTO__
        if (arm(timer, target) != 0) { fail("timer_settime"); goto done; }
#endif
        /* Reproducible synthetic backlog: delay the receiver, not the clock. */
        if (inject && stall_ms(stall_duration_ms) != 0) { fail("nanosleep"); goto done; }
#ifdef __QNXNTO__
        if (wait_ready(chid) != 0) { fail("MsgReceivePulse"); goto done; }
#else
        if (wait_until(target) != 0) { fail("clock wait"); goto done; }
#endif
        const int64_t actual = now();
        if (actual < 0) { fail("clock_gettime"); goto done; }
        /* These deadlines elapsed without an observation; never fabricate pulses. */
        const int64_t skipped = actual > target ? (actual - target)/period : 0;
        rows[i] = (struct row){seq,target-origin,actual-origin,skipped,inject};
        seq += 1+skipped;
        target += (1+skipped)*period;
    }
    puts("source,run,sequence,target_ns,actual_ns,lateness_ns,period_ns,threshold_ns,over_threshold,skipped_after,injected_stall");
    for (long i=0; i<samples; i++) {
        const struct row r = rows[i];
        const int64_t late = r.actual-r.target;
        printf("%s,%s,%" PRId64 ",%" PRId64 ",%" PRId64 ",%" PRId64 ",%" PRId64
               ",%" PRId64 ",%d,%" PRId64 ",%d\n", SOURCE,run,r.seq,r.target,r.actual,late,period,
               threshold_ms*MS_NS,late>threshold_ms*MS_NS,r.skipped,r.injected);
    }
    if (fflush(stdout) || ferror(stdout)) { fail("write CSV"); goto done; }
    result=0;
done:
#ifdef __QNXNTO__
    if (timer_ready) timer_delete(timer);
    if (coid >= 0) ConnectDetach(coid);
    if (chid >= 0) ChannelDestroy(chid);
#endif
    free(rows);
    return result;
}
