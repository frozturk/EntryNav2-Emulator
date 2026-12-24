/* Weston ivi-shell module for the emulator: the window manager. Shows every window iDrive creates, newest on top, lets
   added programs place their own windows (numbers 0x7ec000xx; words of BMW's LayerManagerControl, from window-control.c),
   and turns the PC's keys into the iDrive controller (words of press.py, sent to car.py). */
#include <linux/input-event-codes.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>
#include <weston.h>
#include <ivi-layout-export.h>
static const struct ivi_layout_interface *api; static struct weston_compositor *ec; static struct ivi_layout_layer *layer;
static struct wl_listener on_create, on_configure, on_remove;
static struct weston_output *out(void) { struct weston_output *o; if (wl_list_empty(&ec->output_list)) return NULL; o = wl_container_of(ec->output_list.next, o, link); return o; }
static void ready(void) { struct weston_output *o = out(); if (layer || !o) return;
  layer = api->layer_create_with_dimension(1, o->width, o->height); api->layer_set_visibility(layer, true); api->screen_add_layer(o, layer); api->commit_changes(); }

/* ---- windows, top first ---- */
#define MOST 64
struct window { uint32_t id; struct ivi_layout_surface *s; bool own, shown; double opacity; int from[4], to[4]; /* x, y, w, h */ };
static struct window windows[MOST]; static int count;
static struct window *find(uint32_t id) { for (int i = 0; i < count; i++) if (windows[i].id == id) return &windows[i]; return NULL; }
static void place(struct window *w) {
  if (w->from[2]) api->surface_set_source_rectangle(w->s, w->from[0], w->from[1], w->from[2], w->from[3]);
  if (w->to[2]) api->surface_set_destination_rectangle(w->s, w->to[0], w->to[1], w->to[2], w->to[3]);
  api->surface_set_opacity(w->s, wl_fixed_from_double(w->opacity)); api->surface_set_visibility(w->s, w->shown); }
static void stack(void) { struct ivi_layout_surface *up[MOST]; for (int i = 0; i < count; i++) up[i] = windows[count - 1 - i].s; if (layer) api->layer_set_render_order(layer, up, count); api->commit_changes(); }
static void create(struct wl_listener *l, void *d) { struct ivi_layout_surface *s = d; uint32_t id = api->get_id_of_surface(s); (void)l;
  weston_log("window %u created\n", id); ready(); if (count == MOST) return;
  memmove(windows + 1, windows, count++ * sizeof *windows); windows[0] = (struct window){.id = id, .s = s, .own = id >> 8 == 0x7ec000, .shown = id >> 8 != 0x7ec000, .opacity = 1}; stack(); }
static void removed(struct wl_listener *l, void *d) { (void)l; for (int i = 0; i < count; i++) if (windows[i].s == d) { weston_log("window %u closed\n", windows[i].id); memmove(windows + i, windows + i + 1, (--count - i) * sizeof *windows); stack(); return; } }
static void configure(struct wl_listener *l, void *d) { struct ivi_layout_surface *s = d; struct weston_surface *v = api->surface_get_weston_surface(s); struct window *w = find(api->get_id_of_surface(s)); (void)l; if (!w || !v || v->width <= 0) return;
  weston_log("window %u drawn %dx%d\n", w->id, v->width, v->height);
  if (!w->own || !w->from[2]) memcpy(w->from, (int[]){0, 0, v->width, v->height}, sizeof w->from);
  if (!w->own || !w->to[2]) memcpy(w->to, (int[]){0, 0, v->width, v->height}, sizeof w->to);
  place(w); api->commit_changes(); }

/* ---- LayerManagerControl: one line of words in, its text out, nothing if it failed ---- */
static void rect(FILE *f, const char *name, const int *r) { fprintf(f, "- %s region: x=%d, y=%d, w=%d, h=%d\n", name, r[0], r[1], r[2], r[3]); }
static void answer(char *text, FILE *f) {
  char *w[40] = {0}; int n = 0; for (char *t = strtok(text, " \n"); t && n < 39; t = strtok(NULL, " \n")) w[n++] = t;
  struct weston_output *o = out(); if (!o || n < 2) return;
  uint32_t id = n > 2 ? strtoul(w[2], NULL, 0) : 0; bool get = !strcmp(w[0], "get"), set = !strcmp(w[0], "set"); struct window *x = find(id);
  if (get && !strcmp(w[1], "surfaces")) { fprintf(f, "%d Surface(s):\n", count); for (int i = 0; i < count; i++) fprintf(f, "- Surface %u (0x%x)\n", windows[i].id, windows[i].id); }
  else if (get && !strcmp(w[1], "screen")) fprintf(f, "screen 0 (0x0)\n- resolution: x=%d, y=%d\n- layer render order: 2147483648(0x80000000), \n", o->width, o->height);
  else if (get && !strcmp(w[1], "layer")) { int full[4] = {0, 0, o->width, o->height}; fprintf(f, "layer %u (0x%x)\n- opacity: 1\n- visibility: 1\n- orientation: 0 (up is top)\n", id, id); rect(f, "source", full); rect(f, "destination", full);
    fputs("- surface render order: ", f); for (int i = 0; i < count; i++) fprintf(f, "%u(0x%x), ", windows[i].id, windows[i].id); fputc('\n', f); }
  else if (get && !strcmp(w[1], "surface")) { if (!x) { fprintf(f, "no surface %u\n", id); return; }
    fprintf(f, "surface %u (0x%x)\n- opacity: %g\n- visibility: %d\n", id, id, x->opacity, x->shown); rect(f, "source", x->from); rect(f, "destination", x->to); }
  else if (set && !strcmp(w[1], "layer") && n >= 5 && !strcmp(w[3], "render")) { int top = 0;
    for (char *t = n > 5 ? strtok(w[5], ",") : NULL; t; t = strtok(NULL, ",")) { struct window *y = find(strtoul(t, NULL, 0)); if (!y || y - windows < top) continue;
      struct window keep = *y; memmove(windows + top + 1, windows + top, (y - windows - top) * sizeof *windows); windows[top++] = keep; }
    stack(); fputs("ok\n", f); }
  else if (set && !strcmp(w[1], "surface") && n >= 5 && x) {
    if (!strcmp(w[3], "visibility")) x->shown = atoi(w[4]); else if (!strcmp(w[3], "opacity")) x->opacity = atof(w[4]);
    else if (n == 9 && !strcmp(w[4], "region")) { int *r = !strcmp(w[3], "source") ? x->from : x->to; for (int i = 0; i < 4; i++) r[i] = atoi(w[5 + i]); } else return;
    place(x); api->commit_changes(); fputs("ok\n", f); } }
static int asked(int server, uint32_t mask, void *d) { char text[8192], *reply = NULL; size_t size = 0, all = 0; ssize_t n; (void)mask; (void)d; int s = accept4(server, NULL, NULL, SOCK_CLOEXEC); if (s < 0) return 0;
  setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &(struct timeval){.tv_usec = 200000}, sizeof(struct timeval)); while (all < sizeof text - 1 && (n = read(s, text + all, sizeof text - 1 - all)) > 0) all += n; text[all] = 0;
  if (strncmp(text, "get", 3)) weston_log("placed: %s\n", text);
  FILE *f = open_memstream(&reply, &size); answer(text, f); fclose(f); if (send(s, reply, size, MSG_NOSIGNAL) < 0) weston_log("no answer sent\n"); free(reply); close(s); return 0; }
static void listen_at(const char *path) { struct sockaddr_un here = {.sun_family = AF_UNIX}; int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0); strncpy(here.sun_path, path, sizeof here.sun_path - 1); unlink(path);
  if (bind(s, (struct sockaddr *)&here, sizeof here) || listen(s, 8)) { weston_log("no window control at %s\n", path); return; }
  chmod(path, 0777); wl_event_loop_add_fd(wl_display_get_event_loop(ec->wl_display), s, WL_EVENT_READABLE, asked, NULL); }

static const struct { uint32_t key; const char *words; } keys[] = {
  {KEY_RIGHT, "turn 1"}, {KEY_DOWN, "turn 1"}, {KEY_LEFT, "turn -1"}, {KEY_UP, "turn -1"}, {KEY_ENTER, "push"}, {KEY_SPACE, "push"},
  {KEY_W, "up"}, {KEY_A, "left"}, {KEY_S, "down"}, {KEY_D, "right"},
  {KEY_P, "gear P speed 0"}, {KEY_R, "gear R speed 0"}, {KEY_F, "gear D speed 50"}, {KEY_C, "call switch"},
  {KEY_M, "button 1"}, {KEY_BACKSPACE, "button 2"}, {KEY_O, "button 3"},
  {KEY_1, "button 1"}, {KEY_2, "button 2"}, {KEY_3, "button 3"}, {KEY_4, "button 4"}, {KEY_5, "button 5"}, {KEY_6, "button 6"}, {KEY_7, "button 7"}};
static void tell(const char *how, const char *words) { char text[32]; int n = snprintf(text, sizeof text, "%s%s", how, words);
  struct sockaddr_un to = {.sun_family = AF_UNIX}; int s = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0); const char *path = getenv("EVO_KEYS");
  if (s < 0) return;
  if (path) { strncpy(to.sun_path, path, sizeof to.sun_path - 1); if (sendto(s, text, n, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof to) < 0) weston_log("key %s not sent\n", text); }
  close(s); }
/* A key stays down as long as on the PC, and a held arrow key keeps turning. The first key takes over the whole keyboard, because
   the window system tells only then when a key comes up again; when the window loses the keyboard, all keys come up. */
static bool is_down[sizeof keys / sizeof *keys]; static struct wl_event_source *again; static const char *turning;
static int turn_again(void *u) { (void)u; if (turning) { tell("", turning); wl_event_source_timer_update(again, 60); } return 0; }
static void change(size_t i, bool on) { const char *words = keys[i].words; if (is_down[i] == on) return; is_down[i] = on;
  if (!strncmp(words, "gear", 4) || !strncmp(words, "call", 4)) { if (on) tell("", words); return; }
  if (strncmp(words, "turn", 4)) { tell(on ? "hold " : "let ", words); return; }
  if (on) { tell("", words); turning = words; wl_event_source_timer_update(again, 350); } else if (turning == words) turning = NULL; }
static void on_key(struct weston_keyboard_grab *g, const struct timespec *t, uint32_t key, uint32_t state) { (void)g; (void)t;
  for (size_t i = 0; i < sizeof keys / sizeof *keys; i++) if (keys[i].key == key) change(i, state == WL_KEYBOARD_KEY_STATE_PRESSED); }
static void on_modifiers(struct weston_keyboard_grab *g, uint32_t a, uint32_t b, uint32_t c, uint32_t d, uint32_t e) { (void)g; (void)a; (void)b; (void)c; (void)d; (void)e; }
static void all_up(struct weston_keyboard_grab *g) { for (size_t i = 0; i < sizeof keys / sizeof *keys; i++) change(i, false); weston_keyboard_end_grab(g->keyboard); }
static const struct weston_keyboard_grab_interface hands = {on_key, on_modifiers, all_up}; static struct weston_keyboard_grab whole = {.interface = &hands};
static void pressed(struct weston_keyboard *k, const struct timespec *t, uint32_t key, void *u) { (void)t; (void)key; (void)u; weston_keyboard_start_grab(k, &whole); }
WL_EXPORT int wet_module_init(struct weston_compositor *c, int *argc, char *argv[]) { (void)argc; (void)argv; ec = c;
  again = wl_event_loop_add_timer(wl_display_get_event_loop(c->wl_display), turn_again, NULL);
  for (size_t i = 0; i < sizeof keys / sizeof *keys; i++) weston_compositor_add_key_binding(c, keys[i].key, 0, pressed, NULL);
  api = ivi_layout_get_api(c); if (!api) return -1;
  on_create.notify = create; api->add_listener_create_surface(&on_create); on_configure.notify = configure; api->add_listener_configure_surface(&on_configure);
  on_remove.notify = removed; api->add_listener_remove_surface(&on_remove); if (getenv("EVO_WINDOWS")) listen_at(getenv("EVO_WINDOWS")); return 0; }
