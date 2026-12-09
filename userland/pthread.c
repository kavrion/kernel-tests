/*
 * pthread fixture: create/join, mutex-protected counter and condition variable.
 *
 * The kernel must implement CLONE_THREAD/CLONE_VM, a shared futex and
 * exit_group for glibc pthreads. The program prints "pthread: ok" and exits 0
 * on success; any failure prints "pthread: fail <step>" and exits 1. It uses
 * no local paths and no mandatory environment variables.
 */

#include <pthread.h>
#include <stdio.h>

#define ITERATIONS 10000
#define THREADS 2

static pthread_mutex_t counter_mutex = PTHREAD_MUTEX_INITIALIZER;
static long counter;

static void *counter_thread(void *argument)
{
    (void)argument;
    for (int i = 0; i < ITERATIONS; i++) {
        if (pthread_mutex_lock(&counter_mutex) != 0)
            return (void *)1;
        counter++;
        if (pthread_mutex_unlock(&counter_mutex) != 0)
            return (void *)1;
    }
    return NULL;
}

static pthread_mutex_t cond_mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cond = PTHREAD_COND_INITIALIZER;
static int cond_ready;
static int cond_done;

static void *cond_thread(void *argument)
{
    (void)argument;
    if (pthread_mutex_lock(&cond_mutex) != 0)
        return (void *)1;
    while (!cond_ready) {
        if (pthread_cond_wait(&cond, &cond_mutex) != 0) {
            pthread_mutex_unlock(&cond_mutex);
            return (void *)1;
        }
    }
    cond_done = 1;
    if (pthread_mutex_unlock(&cond_mutex) != 0)
        return (void *)1;
    return NULL;
}

static int fail(const char *step)
{
    printf("pthread: fail %s\n", step);
    return 1;
}

int main(void)
{
    pthread_t threads[THREADS];

    /* The serial console is not a tty for glibc, so keep every marker
     * unbuffered: the smoke can then see progress even if exit_group is
     * missing and the process hangs after printing. */
    setvbuf(stdout, NULL, _IONBF, 0);

    for (int i = 0; i < THREADS; i++) {
        if (pthread_create(&threads[i], NULL, counter_thread, NULL) != 0)
            return fail("create-counter");
    }
    for (int i = 0; i < THREADS; i++) {
        void *result = NULL;
        if (pthread_join(threads[i], &result) != 0)
            return fail("join-counter");
        if (result != NULL)
            return fail("counter-thread");
    }
    if (counter != (long)THREADS * ITERATIONS)
        return fail("counter");
    puts("pthread: join ok");

    pthread_t cond_id;
    void *cond_result = NULL;
    if (pthread_create(&cond_id, NULL, cond_thread, NULL) != 0)
        return fail("create-cond");
    if (pthread_mutex_lock(&cond_mutex) != 0)
        return fail("lock-cond");
    cond_ready = 1;
    if (pthread_cond_signal(&cond) != 0) {
        pthread_mutex_unlock(&cond_mutex);
        return fail("signal-cond");
    }
    if (pthread_mutex_unlock(&cond_mutex) != 0)
        return fail("unlock-cond");
    if (pthread_join(cond_id, &cond_result) != 0)
        return fail("join-cond");
    if (cond_result != NULL || !cond_done)
        return fail("cond");
    puts("pthread: cond ok");
    puts("pthread: ok");
    return 0;
}
