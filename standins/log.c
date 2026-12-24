/* Stand-in for BMW's logging (DLT), for the emulator only: prints messages to stderr instead of sending them to the log service. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
struct ctx { char id[4]; int pos; int8_t *level; }; /* start of DltContext */
static __thread char line[1500]; static __thread size_t used;
static void add(const char *s) { size_t n = strlen(s); if (used + n + 2 > sizeof line) n = sizeof line - used - 2; memcpy(line + used, s, n); used += n; line[used] = 0; }
int dlt_user_log_write_start(struct ctx *c, void *d, int level) { struct timespec t; char b[48]; (void)d; clock_gettime(CLOCK_MONOTONIC, &t); used = 0;
  snprintf(b, sizeof b, "DLT %ld.%03ld %.4s %c ", (long)t.tv_sec % 1000, t.tv_nsec / 1000000, c ? c->id : "?", "OFEWIDV?"[level & 7]); add(b); return 1; }
int dlt_user_log_write_start_id(struct ctx *c, void *d, int level, uint32_t id) { (void)id; return dlt_user_log_write_start(c, d, level); }
int dlt_user_log_write_finish(void *d) { (void)d; line[used] = '\n'; fwrite(line, 1, used + 1, stderr); used = 0; return 0; }
int dlt_user_log_write_string(void *d, const char *s) { (void)d; add(s ? s : "(null)"); add(" "); return 0; }
int dlt_user_log_write_constant_string(void *d, const char *s) { return dlt_user_log_write_string(d, s); }
int dlt_user_log_write_utf8_string(void *d, const char *s) { return dlt_user_log_write_string(d, s); }
#define NUM(name, type, fmt) int dlt_user_log_write_##name(void *d, type v) { char b[32]; (void)d; snprintf(b, sizeof b, fmt " ", v); add(b); return 0; }
NUM(int, int, "%d") NUM(int8, int8_t, "%d") NUM(int16, int16_t, "%d") NUM(int32, int32_t, "%d") NUM(int64, int64_t, "%lld")
NUM(uint, unsigned, "%u") NUM(uint8, uint8_t, "%u") NUM(uint16, uint16_t, "%u") NUM(uint32, uint32_t, "%u") NUM(uint64, uint64_t, "%llu") NUM(bool, uint8_t, "%u")
#ifdef WHOLE_LOG /* for the Bluetooth programs, which wait forever for the log service without this */
struct whole_ctx { char id[4]; int32_t pos; int8_t *level, *trace; };
static int8_t verbose = 6, no_trace;
int dlt_check_library_version(const char *a, const char *b) { (void)a; (void)b; return 0; }
int dlt_register_app(const char *id, const char *text) { (void)id; (void)text; setvbuf(stderr, 0, _IOLBF, 0); return 0; }
int dlt_unregister_app(void) { return 0; }
int dlt_register_context(struct whole_ctx *c, const char *id, const char *text) { (void)text; if (!c) return -1; memset(c, 0, sizeof *c); strncpy(c->id, id ? id : "?", 4); c->level = &verbose; c->trace = &no_trace; return 0; }
int dlt_register_context_ll_ts(struct whole_ctx *c, const char *id, const char *text, int level, int trace) { (void)level; (void)trace; return dlt_register_context(c, id, text); }
int dlt_unregister_context(struct whole_ctx *c) { (void)c; return 0; }
int dlt_user_log_write_raw(void *d, void *p, uint16_t n) { (void)d; (void)p; char b[32]; snprintf(b, sizeof b, "(%u bytes) ", n); add(b); return 0; } /* contents may be private */
#endif
