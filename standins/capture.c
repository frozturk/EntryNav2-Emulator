/* Prints how many frames were drawn in each second (FRAMES). For working on make-shaders.py: when /mock/capture exists (its number: how many frames to skip first), record a frame into /mock/frame:
   frame.txt (each drawing step with its shaders, blending, values and textures), step-N.ppm (a third of the size,
   the picture after that step), texture-N.pam (at most 256x256, with alpha). */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
typedef unsigned int u32;
extern void glGetIntegerv(u32, int *), glGetProgramiv(u32, u32, int *), glGetAttachedShaders(u32, int, int *, u32 *), glGetShaderSource(u32, int, int *, char *);
extern void glGetActiveUniform(u32, u32, int, int *, int *, u32 *, char *), glGetUniformfv(u32, int, float *), glGetUniformiv(u32, int, int *);
extern int glGetUniformLocation(u32, const char *), glGetAttribLocation(u32, const char *);
extern void glActiveTexture(u32), glBindTexture(u32, u32), glTexParameteri(u32, u32, int), glGenTextures(int, u32 *), glDeleteTextures(int, const u32 *);
extern void glGenFramebuffers(int, u32 *), glBindFramebuffer(u32, u32), glDeleteFramebuffers(int, const u32 *), glFramebufferTexture2D(u32, u32, u32, u32, int);
extern void glReadPixels(int, int, int, int, u32, u32, void *), glViewport(int, int, int, int), glUseProgram(u32), glEnable(u32), glDisable(u32), glUniform1i(int, int);
extern unsigned char glIsEnabled(u32), glIsTexture(u32);
extern u32 glCreateShader(u32), glCreateProgram(void), glGetError(void);
extern void glShaderSource(u32, int, const char *const *, const int *), glCompileShader(u32), glAttachShader(u32, u32), glLinkProgram(u32), glBindAttribLocation(u32, u32, const char *);
extern void glBindBuffer(u32, u32), glVertexAttrib2f(u32, float, float), glPixelStorei(u32, int);
#define REAL(name) ({ static __typeof__(&name) f; if (!f) f = (__typeof__(&name))dlsym(RTLD_NEXT, #name); f; })
static struct { int w, h; u32 format; } sizes[8192];
static __thread int recording; static int step; static FILE *out; static char seen[8192];

static int now(u32 what) { int v[4] = {0}; glGetIntegerv(what, v); return v[0]; }
static void size(u32 target, int level, int w, int h, u32 format) { int id; if (target != 0x0DE1 || level) return; id = now(0x8069); if (id > 0 && id < 8192) { sizes[id].w = w; sizes[id].h = h; sizes[id].format = format; } }
void glTexImage2D(u32 t, int l, int inner, int w, int h, int b, u32 f, u32 type, const void *p) { REAL(glTexImage2D)(t, l, inner, w, h, b, f, type, p); size(t, l, w, h, f); }
void glCompressedTexImage2D(u32 t, int l, u32 f, int w, int h, int b, int n, const void *p) { REAL(glCompressedTexImage2D)(t, l, f, w, h, b, n, p); size(t, l, w, h, f); }

static void save(const char *name, int w, int h, int every, int alpha) {
  static unsigned char p[1440 * 1440 * 4]; char path[80]; FILE *f; int x, y;
  if (w * h > 1440 * 1440) return;
  glPixelStorei(0x0D05, 1); glReadPixels(0, 0, w, h, 0x1908, 0x1401, p);
  snprintf(path, sizeof path, "/mock/frame/%s", name); if (!(f = fopen(path, "wb"))) return;
  if (alpha) fprintf(f, "P7\nWIDTH %d\nHEIGHT %d\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n", w, h); else fprintf(f, "P6\n%d %d\n255\n", w / every, h / every);
  for (y = alpha ? 0 : h / every - 1; alpha ? y < h : y >= 0; y += alpha ? 1 : -1) for (x = 0; x < w / every; x++) fwrite(p + (y * every * w + x * every) * 4, alpha ? 4 : 3, 1, f);
  fclose(f);
}
extern void glVertexAttribPointer(u32, int, u32, unsigned char, int, const void *), glEnableVertexAttribArray(u32), glDisableVertexAttribArray(u32), glColorMask(unsigned char, unsigned char, unsigned char, unsigned char);
extern void glGetVertexAttribiv(u32, u32, int *), glGetVertexAttribPointerv(u32, u32, void **), glDrawArrays(u32, int, int);
/* draw the texture into a small picture of our own, because compressed ones can't be read directly */
static void texture(int id) {
  static u32 program; static const float corners[] = {-1, -1, 1, -1, -1, 1, 1, 1}; static const u32 off[] = {0x0BE2, 0x0B71, 0x0C11, 0x0B44, 0x0B90}; unsigned char was[5];
  int i, view[4], mask[4], on, n, type, norm, stride, buffer, w = 256, h = 256, before = now(0x8B8D), target = now(0x8CA6), bound = now(0x8894); void *at; u32 fb, pic; char name[40];
  if (id <= 0 || id >= 8192 || seen[id]) return;
  seen[id] = 1;
  if (sizes[id].w) { w = sizes[id].w < 256 ? sizes[id].w : 256; h = sizes[id].h < 256 ? sizes[id].h : 256; }
  if (!program) { const char *v = "attribute vec2 p; varying vec2 c; void main() { c = p * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }", *f = "precision highp float; varying vec2 c; uniform sampler2D t; void main() { gl_FragColor = texture2D(t, c); }"; u32 a = glCreateShader(0x8B31), b = glCreateShader(0x8B30);
    glShaderSource(a, 1, &v, 0); glCompileShader(a); glShaderSource(b, 1, &f, 0); glCompileShader(b); program = glCreateProgram(); glAttachShader(program, a); glAttachShader(program, b); glBindAttribLocation(program, 0, "p"); glLinkProgram(program); }
  glGetIntegerv(0x0BA2, view); glGetIntegerv(0x0C23, mask);
  for (i = 0; i < 5; i++) { was[i] = glIsEnabled(off[i]); glDisable(off[i]); }
  glGetVertexAttribiv(0, 0x8622, &on); glGetVertexAttribiv(0, 0x8623, &n); glGetVertexAttribiv(0, 0x8625, &type); glGetVertexAttribiv(0, 0x886A, &norm); glGetVertexAttribiv(0, 0x8624, &stride); glGetVertexAttribiv(0, 0x889F, &buffer); glGetVertexAttribPointerv(0, 0x8645, &at);
  glGenTextures(1, &pic); glBindTexture(0x0DE1, pic); REAL(glTexImage2D)(0x0DE1, 0, 0x1908, w, h, 0, 0x1908, 0x1401, 0); glTexParameteri(0x0DE1, 0x2801, 0x2600);
  glGenFramebuffers(1, &fb); glBindFramebuffer(0x8D40, fb); glFramebufferTexture2D(0x8D40, 0x8CE0, 0x0DE1, pic, 0); glBindTexture(0x0DE1, id);
  glUseProgram(program); glUniform1i(glGetUniformLocation(program, "t"), now(0x84E0) - 0x84C0); glViewport(0, 0, w, h); glColorMask(1, 1, 1, 1);
  glBindBuffer(0x8892, 0); glVertexAttribPointer(0, 2, 0x1406, 0, 0, corners); glEnableVertexAttribArray(0); REAL(glDrawArrays)(5, 0, 4);
  snprintf(name, sizeof name, "texture-%d.pam", id); save(name, w, h, 1, 1);
  glBindBuffer(0x8892, buffer); glVertexAttribPointer(0, n, type, norm, stride, at); if (!on) glDisableVertexAttribArray(0);
  glBindBuffer(0x8892, bound); glBindFramebuffer(0x8D40, target); glDeleteFramebuffers(1, &fb); glDeleteTextures(1, &pic); glUseProgram(before);
  glViewport(view[0], view[1], view[2], view[3]); glColorMask(mask[0], mask[1], mask[2], mask[3]);
  for (i = 0; i < 5; i++) if (was[i]) glEnable(off[i]);
}

extern void glGetActiveAttrib(u32, u32, int, int *, int *, u32 *, char *); extern void *glMapBufferRange(u32, long, long, u32); extern unsigned char glUnmapBuffer(u32); extern void glGetBufferParameteriv(u32, u32, int *);
/* lowest and highest value of each vertex input */
static void inputs(int program) {
  int i, k, n, many, at, size, type, norm, stride, buffer, total, before = now(0x8894); u32 kind; char name[80]; void *offset;
  glGetProgramiv(program, 0x8B89, &n);
  for (i = 0; i < n; i++) {
    glGetActiveAttrib(program, i, sizeof name, 0, &many, &kind, name); if ((at = glGetAttribLocation(program, name)) < 0) continue;
    glGetVertexAttribiv(at, 0x8623, &size); glGetVertexAttribiv(at, 0x8625, &type); glGetVertexAttribiv(at, 0x886A, &norm); glGetVertexAttribiv(at, 0x8624, &stride); glGetVertexAttribiv(at, 0x889F, &buffer); glGetVertexAttribPointerv(at, 0x8645, &offset);
    fprintf(out, "  in %s: %d x %x norm %d stride %d buffer %d;", name, size, type, norm, stride, buffer);
    if (buffer && (type == 0x1406 || type == 0x1401)) { unsigned char *b; glBindBuffer(0x8892, buffer); glGetBufferParameteriv(0x8892, 0x8764, &total); b = glMapBufferRange(0x8892, 0, total, 1); glGetError();
      if (b) { int step = stride ? stride : size * (type == 0x1406 ? 4 : 1); for (k = 0; k < size; k++) { float low = 1e30f, high = -1e30f; long o; for (o = (long)offset; o + size * (type == 0x1406 ? 4 : 1) <= total; o += step) { float v = type == 0x1406 ? ((float *)(void *)(b + o))[k] : b[o + k] / 255.f; if (v < low) low = v; if (v > high) high = v; } fprintf(out, " %g..%g", low, high); } glUnmapBuffer(0x8892); } }
    fputc('\n', out); }
  glBindBuffer(0x8892, before);
}
static void record(int count) {
  int program = now(0x8B8D), n = 0, i, k, unit = now(0x84E0), view[4]; u32 shaders[4]; char text[200], name[80];
  glGetIntegerv(0x0BA2, view); fprintf(out, "\nstep %d: %d points, into %d, view %d %d %d %d, blend %d %x %x\n", ++step, count, now(0x8CA6), view[0], view[1], view[2], view[3], glIsEnabled(0x0BE2), now(0x80C9), now(0x80C8));
  glGetAttachedShaders(program, 4, &n, shaders);
  for (i = 0; i < n; i++) { char *file; glGetShaderSource(shaders[i], sizeof text, 0, text); file = strstr(text, "// "); file = file ? file + 3 : text; file[strcspn(file, "\n")] = 0; fprintf(out, "  %s\n", file); }
  inputs(program); glGetProgramiv(program, 0x8B86, &n);
  for (i = 0; i < n; i++) {
    int many, at; u32 type; float v[16] = {0}; int s; glGetActiveUniform(program, i, sizeof name, 0, &many, &type, name); at = glGetUniformLocation(program, name);
    if (type == 0x8B5E || type == 0x8B60 || type == 0x8D66) { glGetUniformiv(program, at, &s); glActiveTexture(0x84C0 + s); k = now(type == 0x8B60 ? 0x8514 : 0x8069);
      fprintf(out, "  %s = %s %d (%dx%d %x)\n", name, type == 0x8B60 ? "cube" : "texture", k, k < 8192 ? sizes[k].w : 0, k < 8192 ? sizes[k].h : 0, k < 8192 ? sizes[k].format : 0); if (type == 0x8B5E) texture(k); continue; }
    glGetUniformfv(program, at, v); k = type == 0x8B50 ? 2 : type == 0x8B51 ? 3 : type == 0x8B52 ? 4 : type == 0x8B5B ? 9 : type == 0x8B5C ? 16 : 1;
    fprintf(out, "  %s[%d] =", name, many); for (at = 0; at < k; at++) fprintf(out, " %g", v[at]); fputc('\n', out); }
  glActiveTexture(unit);
}
static void after(void) { char name[40]; int view[4]; u32 error = glGetError(); if (error) fprintf(out, "  drawing failed: %x\n", error); glGetIntegerv(0x0BA2, view); snprintf(name, sizeof name, "step-%03d.ppm", step); save(name, view[2] + view[0], view[3] + view[1], 3, 0); }
void glDrawElements(u32 mode, int count, u32 type, const void *p) { if (recording) record(count); REAL(glDrawElements)(mode, count, type, p); if (recording) after(); }
void glDrawArrays(u32 mode, int first, int count) { if (recording) record(count); REAL(glDrawArrays)(mode, first, count); if (recording) after(); }
extern u32 eglSwapBuffers(void *, void *);
u32 eglSwapBuffers(void *d, void *s) {
  static int skip, frames; static time_t second; time_t t = time(0);
  if (t != second) { if (frames) fprintf(stderr, "FRAMES %d\n", frames); frames = 0; second = t; }
  frames++;
  if (recording) { recording = 0; fclose(out); rename("/mock/frame/part.txt", "/mock/frame/frame.txt"); }
  else if (skip > 0) skip--;
  else if (!access("/mock/capture", F_OK) && !skip) { FILE *f = fopen("/mock/capture", "r"); if (!f || fscanf(f, "%d", &skip) != 1 || skip <= 0) skip = 0; if (f) fclose(f); if (skip) { rename("/mock/capture", "/mock/capture-now"); return REAL(eglSwapBuffers)(d, s); } }
  if (!recording && !skip && (!access("/mock/capture", F_OK) || !access("/mock/capture-now", F_OK))) { unlink("/mock/capture-now"); unlink("/mock/capture"); mkdir("/mock/frame", 0755); if ((out = fopen("/mock/frame/part.txt", "w"))) { recording = 1; step = 0; memset(seen, 0, sizeof seen); } }
  return REAL(eglSwapBuffers)(d, s);
}
