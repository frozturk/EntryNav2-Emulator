/* For the emulator only: when iDrive loads a shader compiled for the car's graphics chip, load the PC version from make-shaders.py. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned int u32;
extern void glShaderSource(u32, int, const char *const *, const int *);
extern void glCompileShader(u32);
extern void glGetShaderiv(u32, u32, int *);
extern void glGetShaderInfoLog(u32, int, int *, char *);
void glShaderBinary(int n, const u32 *shaders, u32 format, const void *data, int size) {
  const unsigned char *b = data; u32 h = 0x811c9dc5; int i, got, ok; char path[64], info[600] = ""; static char text[1 << 16]; const char *t = text; FILE *f; (void)format;
  for (i = 0; i < size; i++) h = (h ^ b[i]) * 0x01000193;
  snprintf(path, sizeof path, "/mock/shaders/%08x.glsl", h);
  if (!(f = fopen(path, "r"))) { fprintf(stderr, "SHADER %08x, %d bytes: no PC version\n", h, size); return; }
  got = fread(text, 1, sizeof text - 1, f); fclose(f); text[got] = 0;
  for (i = 0; i < n; i++) { glShaderSource(shaders[i], 1, &t, 0); glCompileShader(shaders[i]); glGetShaderiv(shaders[i], 0x8B81, &ok);
    if (!ok) glGetShaderInfoLog(shaders[i], sizeof info, 0, info);
    { const char *name = strstr(text, "// "); name = name ? name + 3 : "?"; fprintf(stderr, "SHADER %.*s %s %s\n", (int)strcspn(name, "\n"), name, ok ? "ok" : "FAILED", info); } } }
/* "active" may not be a name on the PC, so make-shaders.py calls it active_word */
int glGetUniformLocation(u32 program, const char *name) {
  static int (*real)(u32, const char *); if (!real) real = (int (*)(u32, const char *))dlsym(RTLD_NEXT, "glGetUniformLocation");
  return real(program, strcmp(name, "active") ? name : "active_word"); }
void glGetActiveUniform(u32 program, u32 index, int size, int *length, int *count, u32 *type, char *name) {
  static void (*real)(u32, u32, int, int *, int *, u32 *, char *); if (!real) real = (void (*)(u32, u32, int, int *, int *, u32 *, char *))dlsym(RTLD_NEXT, "glGetActiveUniform");
  real(program, index, size, length, count, type, name);
  if (name && !strcmp(name, "active_word")) { name[6] = 0; if (length) *length = 6; } }
