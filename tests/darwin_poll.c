// macOS, standalone: cc tests/darwin_poll.c $(pkg-config --cflags --libs glib-2.0) -o <temp>
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <glib.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/select.h>
#include <unistd.h>

// QEMU's conversion on the bounded intervals exercised by this test.
static int qemu_timeout_ns_to_ms(int64_t ns)
{
    return ns < 0 ? -1 : (int)((ns + 999999) / 1000000);
}

static int waits, inject = -1, signal_once;
static int observe(int n, fd_set *in, fd_set *out, fd_set *exc,
                   const struct timespec *delay, const sigset_t *mask)
{
    waits++;
    assert(delay->tv_sec == 0 && delay->tv_nsec > 0 && delay->tv_nsec <= 1000000);
    if (signal_once) {
        signal_once = 0;
        errno = EINTR;
        return -1;
    }
    if (inject >= 0) {
        // Publish after the initial nonblocking poll. The fd must wake the
        // actual pselect and remain readable for GLib's final poll.
        assert(write(inject, "x", 1) == 1);
        inject = -1;
        int rc = pselect(n, in, out, exc, delay, mask);
        assert(rc == 1);
        return rc;
    }
    return pselect(n, in, out, exc, delay, mask);
}

#define pselect observe
#include "../hardware/native/fp2-poll.inc"
#undef pselect

static double sample(GPollFD *p)
{
    const int count = 100;
    gint64 start = g_get_monotonic_time();
    for (int i=0;i<count;i++) assert(fp2_poll_ns(p, 1, 80000) == 0);
    return (g_get_monotonic_time() - start) / (double)count;
}

// GLib backends differ in how they represent EOF and invalid descriptors.
static void compare_with_glib(GPollFD p)
{
    GPollFD actual = p;
    int expected = g_poll(&p, 1, 1);
    int saved = errno;
    int result = fp2_poll_ns(&actual, 1, 50000);
    assert(result == expected);
    if (result < 0) assert(errno == saved);
    else assert(actual.revents == p.revents);
}

int main(void)
{
    int fds[2];
    assert(pipe(fds) == 0);
    GPollFD pairs[] = {{fds[0], G_IO_IN | G_IO_HUP | G_IO_ERR, 0},
                       {fds[0], G_IO_IN, 0}, {-1, G_IO_IN, 0}};
    unsetenv("FP2_LIVE");
    double normal = sample(pairs);
    assert(waits == 0);
    setenv("FP2_LIVE", "1", 1);
    double live = sample(pairs);
    assert(waits == 100 && live >= 79);
    printf("80 us, mean elapsed: %.1f us ordinary / %.1f us FP2_LIVE\n", normal, live);
    assert(fp2_poll_ns(pairs, 1, 0) == 0);
    assert(fp2_poll_ns(pairs, 1, 1000000) == 0);
    assert(waits == 100);
    assert(fp2_poll_ns(NULL, 0, 1) == 0 && waits == 101);
    signal_once = 1;
    assert(fp2_poll_ns(pairs, 1, 90000) == -1 && errno == EINTR && waits == 102);
    inject = fds[1];
    int ready = fp2_poll_ns(pairs, 3, 999999);
    assert(ready > 0 && waits == 103);
    assert(pairs[0].revents == G_IO_IN && pairs[1].revents == G_IO_IN && !pairs[2].revents);
    // Darwin may count the ready descriptor once even when both slots fire.
    assert(ready == g_poll(pairs, 3, 0));
    assert(fp2_poll_ns(pairs, 3, -1) == ready && waits == 103);
    assert(fp2_poll_ns(pairs, 3, 1000) == ready && waits == 103);
    char x;
    assert(read(fds[0], &x, 1) == 1 && x == 'x');
    GPollFD writable = {fds[1], G_IO_OUT, 0};
    assert(fp2_poll_ns(&writable, 1, 50000) == 1 && (writable.revents & G_IO_OUT));
    int high = fcntl(fds[0], F_DUPFD, FD_SETSIZE);
    if (high >= 0) {
        GPollFD p = {high, G_IO_IN, 0};
        compare_with_glib(p);
        assert(waits == 103);
        close(high);
    }
    close(fds[1]);
    compare_with_glib(pairs[0]);
    close(fds[0]);
    compare_with_glib(pairs[0]);
    puts("PASS timeout bounds, fd wake, duplicate and negative fds, EINTR, OUT, HUP, NVAL");
}
