/* Stand-in for the car's own values (gear, speed, calls, park assist), for the emulator only.
 * In the car, BMW's data service tells apps in iDrive's menu when such a value changes. Here nobody sends any, so this does:
 * it remembers which app wants which value and passes on what car.py writes into /var/run/vehicle, one "name value" per line,
 * through the same BMW function. Only for apps in the menu; iDrive's own pages (car status, on-board computer) get their data elsewhere. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#define ADD _ZN3bmw9PluginApp33cdsAddPropertyChangedEventHandlerERNS_11BasicStringIcEEjRKNS_8DelegateIbRKNS1_ItEEvvvEE
#define REMOVE _ZN3bmw9PluginApp36cdsRemovePropertyChangedEventHandlerERNS_11BasicStringIcEE
#define FINALIZE _ZN3bmw9PluginApp10onFinalizeEv
enum { WANTED = 256, APPS = 64, EVERY_MS = 100 };
struct text { char *data; };
static struct { void *app; char name[64], last[96]; } wanted[WANTED];
static struct task { void **table; void *app; void *functions[5]; double ended; } tasks[APPS]; /* BMW's Runnable: a table of functions, the third is run() */
static void *next(const char *name) { void *f = dlsym(RTLD_NEXT, name); if (!f) f = dlsym(RTLD_DEFAULT, name); if (!f) fprintf(stderr, "vehicle: no %s\n", name); return f; }
#define NEXT(f, type, name) static __typeof__(type) f; if (!f) f = (type)next(name)

static void tell(void *app, const char *name, const char *value) {
  NEXT(narrow, void (*)(struct text *, const char *), "_ZN3bmw11BasicStringIcEC1EPKc"); NEXT(narrow_end, void (*)(struct text *), "_ZN3bmw11BasicStringIcED1Ev");
  NEXT(wide, void (*)(struct text *, const unsigned short *), "_ZN3bmw11BasicStringItEC1EPKt"); NEXT(wide_end, void (*)(struct text *), "_ZN3bmw11BasicStringItED1Ev");
  NEXT(update, void (*)(void *, struct text *, struct text *), "_ZN3bmw9PluginApp15invokeCDSUpdateERNS_11BasicStringIcEERNS1_ItEE");
  if (!narrow || !narrow_end || !wide || !wide_end || !update) return;
  unsigned short letters[96]; size_t i = 0; for (; value[i] && i < 95; i++) letters[i] = (unsigned char)value[i];
  letters[i] = 0; struct text n = {0}, v = {0}; narrow(&n, name); wide(&v, letters); update(app, &n, &v); wide_end(&v); narrow_end(&n);
  fprintf(stderr, "vehicle: %s %s\n", name, value); }

static void again(struct task *t) { NEXT(post, void (*)(void *, void *, unsigned), "_ZN3bmw9PluginApp4postEPNS_8RunnableEj"); if (post) post(t->app, t, EVERY_MS); }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void look(struct task *t) { /* on iDrive's own thread, like the real ones */
  void *app = t->app; if (!app) return;
  char all[1024], *rest; int f = open("/var/run/vehicle", O_RDONLY | O_CLOEXEC); ssize_t n = f < 0 ? 0 : read(f, all, sizeof all - 1); if (f >= 0) close(f);
  all[n > 0 ? n : 0] = 0;
  for (char *line = strtok_r(all, "\n", &rest); line; line = strtok_r(NULL, "\n", &rest)) {
    char *value = strchr(line, ' '); if (!value) continue;
    *value++ = 0;
    for (int i = 0; i < WANTED; i++) if (wanted[i].app == app && !strcmp(wanted[i].name, line) && strncmp(wanted[i].last, value, sizeof wanted[i].last - 1)) {
      snprintf(wanted[i].last, sizeof wanted[i].last, "%s", value); tell(app, line, value); } }
  if (t->app) again(t); }
static void nothing(struct task *t) { (void)t; }
static void start(void *app) { struct task *t = NULL;
  for (int i = 0; i < APPS; i++) { if (tasks[i].app == app) return; if (!t && (!tasks[i].table || (tasks[i].ended > 0 && now() - tasks[i].ended > 2))) t = &tasks[i]; } /* iDrive may still touch one that has just ended */
  void **bmw = dlsym(RTLD_DEFAULT, "_ZTVN3bmw8RunnableE"); if (!t || !bmw) { fprintf(stderr, "vehicle: cannot start\n"); return; }
  memcpy(t->functions, bmw, sizeof t->functions); t->functions[2] = t->functions[3] = (void *)nothing; t->functions[4] = (void *)look; /* never freed */
  t->table = t->functions + 2; t->app = app; t->ended = 0; again(t); }

void ADD(void *app, struct text *name, unsigned id, const void *handler) {
  NEXT(real, void (*)(void *, struct text *, unsigned, const void *), "_ZN3bmw9PluginApp33cdsAddPropertyChangedEventHandlerERNS_11BasicStringIcEEjRKNS_8DelegateIbRKNS1_ItEEvvvEE");
  if (real) real(app, name, id, handler);
  if (!name || !name->data) return;
  int at = -1; for (int i = WANTED - 1; i >= 0; i--) if (!wanted[i].app || (wanted[i].app == app && !strcmp(wanted[i].name, name->data))) at = i;
  if (at < 0) return;
  wanted[at].app = app; wanted[at].last[0] = 0; snprintf(wanted[at].name, sizeof wanted[at].name, "%s", name->data); start(app); }
void REMOVE(void *app, struct text *name) {
  NEXT(real, void (*)(void *, struct text *), "_ZN3bmw9PluginApp36cdsRemovePropertyChangedEventHandlerERNS_11BasicStringIcEE");
  for (int i = 0; name && name->data && i < WANTED; i++) if (wanted[i].app == app && !strcmp(wanted[i].name, name->data)) wanted[i].app = NULL;
  if (real) real(app, name); }
void FINALIZE(void *app) { NEXT(real, void (*)(void *), "_ZN3bmw9PluginApp10onFinalizeEv");
  for (int i = 0; i < WANTED; i++) if (wanted[i].app == app) wanted[i].app = NULL;
  for (int i = 0; i < APPS; i++) if (tasks[i].app == app) { tasks[i].app = NULL; tasks[i].ended = now(); }
  if (real) real(app); }
