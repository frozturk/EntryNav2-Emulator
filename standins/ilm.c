/* Stand-in for BMW's window manager library (ILM), for the emulator only.
 * Keeps layers and windows in memory, logs every command, and hands windows to Weston's ivi-shell. */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wayland-client.h>
extern const struct wl_interface ivi_application_interface, ivi_surface_interface;
typedef unsigned int u32;
#define MAXN 256
struct item { u32 id, w, h, sx, sy, sw, sh, dx, dy, dw, dh, vis, n, on[MAXN]; float op; };
static struct item layers[MAXN], surfs[MAXN]; static int nl, ns;
static struct wl_display *dpy; static struct wl_proxy *app;
static void say(const char *f, ...) { va_list a; va_start(a, f); fputs("ILM ", stderr); vfprintf(stderr, f, a); fputc('\n', stderr); va_end(a); }
static struct item *get(struct item *t, int *n, u32 id) {
  int i; for (i = 0; i < *n; i++) if (t[i].id == id) return &t[i];
  if (*n == MAXN) return &t[0];
  memset(&t[*n], 0, sizeof *t); t[*n].id = id; t[*n].op = 1; return &t[(*n)++]; }
#define L(id) get(layers, &nl, id)
#define S(id) get(surfs, &ns, id)
static void global(void *d, struct wl_registry *r, u32 name, const char *i, u32 v) {
  (void)d; (void)v; if (!strcmp(i, "ivi_application")) app = wl_registry_bind(r, name, &ivi_application_interface, 1); }
static void gone(void *d, struct wl_registry *r, u32 n) { (void)d; (void)r; (void)n; }
static const struct wl_registry_listener rl = { global, gone };
int ilm_initWithNativedisplay(void *d) {
  struct wl_registry *r; say("init display=%p", d); dpy = d; if (!d || app) return 0;
  r = wl_display_get_registry(dpy); wl_registry_add_listener(r, &rl, 0); wl_display_roundtrip(dpy);
  say("ivi_application %s", app ? "found" : "MISSING"); return 0; }
int ilm_destroy(void) { say("destroy"); return 0; }
int ilm_commitChanges(void) { if (dpy) wl_display_flush(dpy); return 0; }
int ilm_displaySetRenderOrder(u32 disp, u32 *ids, u32 n) { u32 i; say("screen %u order, %u layers", disp, n); for (i = 0; i < n; i++) say("  layer %u", ids[i]); return 0; }
static int list(u32 *src, int n, int *len, u32 **out) { *out = malloc((n + 1) * sizeof(u32)); memcpy(*out, src, n * sizeof(u32)); *len = n; return 0; }
int ilm_getLayerIDs(int *len, u32 **out) { u32 a[MAXN]; int i; for (i = 0; i < nl; i++) a[i] = layers[i].id; return list(a, nl, len, out); }
int ilm_getSurfaceIDsOnLayer(u32 l, int *len, u32 **out) { return list(L(l)->on, L(l)->n, len, out); }
struct props { float op; u32 sx, sy, sw, sh, ow, oh, dx, dy, dw, dh, orient, vis; };
int ilm_getPropertiesOfSurface(u32 id, struct props *p) { struct item *s = S(id); struct props q = { s->op, s->sx, s->sy, s->sw, s->sh, s->w, s->h, s->dx, s->dy, s->dw, s->dh, 0, s->vis }; *p = q; return 0; }
int ilm_layerAddNotification(u32 l, void *cb) { say("layer %u notify %p", l, cb); return 0; }
int ilm_layerAddSurface(u32 l, u32 s) { struct item *x = L(l); int i; say("layer %u + window %u", l, s); for (i = 0; i < (int)x->n; i++) if (x->on[i] == s) return 0; if (x->n < MAXN) x->on[x->n++] = s; return 0; }
int ilm_layerCreateWithDimension(u32 *id, u32 w, u32 h) { struct item *x; if (*id == 0xFFFFFFFFu) *id = 9000 + nl; x = L(*id); x->w = x->sw = x->dw = w; x->h = x->sh = x->dh = h; say("layer %u created %ux%u", *id, w, h); return 0; }
int ilm_layerGetVisibility(u32 l, u32 *v) { *v = L(l)->vis; return 0; }
int ilm_layerSetVisibility(u32 l, u32 v) { if (L(l)->vis != v) say("layer %u visible=%u", l, v); L(l)->vis = v; return 0; }
int ilm_layerSetOpacity(u32 l, float o) { L(l)->op = o; return 0; }
int ilm_layerSetRenderOrder(u32 l, u32 *ids, int n) { struct item *x = L(l); if (n > MAXN) n = MAXN; memcpy(x->on, ids, n * sizeof(u32)); x->n = n; say("layer %u order, %d windows", l, n); return 0; }
#define RECT(kind, T, a, b, c, d) int ilm_##kind(u32 id, u32 x, u32 y, u32 w, u32 h) { struct item *t = T(id); if (t->a != x || t->b != y || t->c != w || t->d != h) say(#kind " %u %u,%u %ux%u", id, x, y, w, h); t->a = x; t->b = y; t->c = w; t->d = h; return 0; }
RECT(layerSetSourceRectangle, L, sx, sy, sw, sh)
RECT(layerSetDestinationRectangle, L, dx, dy, dw, dh)
RECT(surfaceSetSourceRectangle, S, sx, sy, sw, sh)
RECT(surfaceSetDestinationRectangle, S, dx, dy, dw, dh)
int ilm_surfaceSetVisibility(u32 s, u32 v) { if (S(s)->vis != v) say("window %u visible=%u", s, v); S(s)->vis = v; return 0; }
int ilm_surfaceCreate(void *native, int w, int h, int fmt, u32 *id) {
  struct item *x; if (*id == 0xFFFFFFFFu) *id = 90000 + ns; x = S(*id); x->w = x->sw = x->dw = w; x->h = x->sh = x->dh = h;
  say("window %u created %dx%d format %d", *id, w, h, fmt);
  if (app && native) { wl_proxy_marshal_constructor(app, 0, &ivi_surface_interface, *id, native, NULL); wl_display_flush(dpy); }
  return 0; }
