/* Stand-in for the car's stored settings, for the emulator only.
 * Answers from files in /mock (setting name with '/' as '_'), otherwise says "not stored"; logs every request once. */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#define NONE (-6) /* any negative value: iDrive only checks "greater than 0" */
static void path(char *p, size_t n, const char *key) { char *c; snprintf(p, n, "/mock/%s", key); for (c = p + 6; *c; c++) if (*c == '/') *c = '_'; }
static void note(const char *what, unsigned db, const char *key, unsigned user, unsigned seat, int len, int got) {
  static char seen[4096][72]; static int n; char k[72]; int i; snprintf(k, sizeof k, "%s %s", what, key);
  for (i = 0; i < n; i++) if (!strcmp(seen[i], k)) return;
  if (n < 4096) strcpy(seen[n++], k);
  fprintf(stderr, "SET %s db=%x key=%s user=%u seat=%u len=%d -> %d\n", what, db, key, user, seat, len, got); }
int pclKeyGetSize(unsigned db, const char *key, unsigned user, unsigned seat) {
  char p[256]; struct stat st; int r = NONE; path(p, sizeof p, key); if (!stat(p, &st)) r = st.st_size; note("size", db, key, user, seat, 0, r); return r; }
int pclKeyReadData(unsigned db, const char *key, unsigned user, unsigned seat, unsigned char *buf, int len) {
  char p[256]; int f, r = NONE; path(p, sizeof p, key); if ((f = open(p, O_RDONLY)) >= 0) { r = read(f, buf, len); close(f); }
  if (r >= 0 && r < len && !strncmp(key, "coding/", 7)) { memset(buf + r, 0, len - r); r = len; } /* BMW's Bluetooth programs take only a full block */
  note("read", db, key, user, seat, len, r); return r; }
int pclKeyWriteData(unsigned db, const char *key, unsigned user, unsigned seat, unsigned char *buf, int len) {
  char p[256]; int f, r = NONE; path(p, sizeof p, key); if ((f = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644)) >= 0) { r = write(f, buf, len); close(f); } note("write", db, key, user, seat, len, r); return r; }
