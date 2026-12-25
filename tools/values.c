/* values: which functions of the car are plain values, according to BMW's own code. "Get" only reads a value; sent to an action the
   same number means "abort". Runs in the emulator's copy of the car's software, see questions.sh.
   BMW's libhmil6services.so has a class for each block, with an object for each function. This makes these objects, without a
   connection to anything, and prints for each: block function class. Names of the block classes come from standard input. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { ROOM = 1 << 18 };
static void *library;
static char *object;
static unsigned block;

/* these stand in for BMW's functions with the same names (the library looks here first) */
void _ZN8CPxyBaseC2Ehh(void *self, unsigned char id, unsigned char instance) {
  static void (*real)(void *, unsigned char, unsigned char);
  if (!real) { void *f = dlsym(library, "_ZN8CPxyBaseC2Ehh"); memcpy(&real, &f, sizeof f); }
  block = id;
  real(self, id, instance);
}
void _ZN17CSvcFunctionProxy13initProxyDataEP8CSvcBaset(void **function, void *owner, unsigned short number) {
  Dl_info at;
  if (owner == object && dladdr(*function, &at) && at.dli_sname) printf("%02x %03x %s\n", block, number, at.dli_sname);
}
void _ZN8CSvcBase4initEv(void *self) { (void)self; }

int main(void) {
  void *lib = dlopen("libhmil6services.so", RTLD_LAZY | RTLD_GLOBAL);
  library = dlopen("libvmostcpp.so.1", RTLD_LAZY);
  if (!lib || !library) return fprintf(stderr, "%s\n", dlerror()), 1;
  char name[200], symbol[240];
  while (scanf("%199s", name) == 1) {
    void (*make)(void *, unsigned char), (*init)(void *), *f;
    snprintf(symbol, sizeof symbol, "_ZN%sC1Eh", name);
    if (!(f = dlsym(lib, symbol))) continue;
    memcpy(&make, &f, sizeof f);
    snprintf(symbol, sizeof symbol, "_ZN%s4initEv", name);
    if (!(f = dlsym(lib, symbol))) continue;
    memcpy(&init, &f, sizeof f);
    if (!(object = calloc(1, ROOM))) return 1;
    make(object, 1);
    init(object);
    fflush(stdout);
  }
  _exit(0); /* without BMW's cleaning up */
}
