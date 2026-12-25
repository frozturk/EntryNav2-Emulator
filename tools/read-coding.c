/* read-coding: print the car's coding, one block per line: name and data (hex), and "end". Runs in the car, see record_car.py.
   It makes the same three calls as BMW's own speechstarter, which reads the coding at every start of the car. It writes nothing. */
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>

int main(void) {
  static const char *const names[] = {"HMI", "EXBOX", "AUDIO_TUNER_TRAFFIC", "TELEFON_TELEMATIK_ONLINE", "SYSTEM_EINSTELLUNGEN", "DISPLAY_PIP_CONFIG",
    "NAVIGATION", "LANGUAGE", "FES", "EFFICIENT_DYNAMICS", "SARAH", "TOUCH_COMMAND", "HUD", "KOMBI", "CAF_ID"};
  void *lib = dlopen("libpersistence_client_library.so.7", RTLD_NOW), *f[3];
  if (!lib) return fprintf(stderr, "%s\n", dlerror()), 1;
  int (*start)(const char *, int), (*read_data)(unsigned, const char *, unsigned, unsigned, unsigned char *, int), (*end)(void);
  if (!(f[0] = dlsym(lib, "pclInitLibrary")) || !(f[1] = dlsym(lib, "pclKeyReadData")) || !(f[2] = dlsym(lib, "pclDeinitLibrary"))) return fprintf(stderr, "another library version\n"), 1;
  memcpy(&start, &f[0], sizeof start); memcpy(&read_data, &f[1], sizeof read_data); memcpy(&end, &f[2], sizeof end);
  if (start("custom", 0) < 0) return fprintf(stderr, "the settings service does not answer\n"), 1;
  int bad = 0;
  for (unsigned i = 0; i < sizeof names / sizeof *names; i++) {
    unsigned char data[1024]; char key[64];
    snprintf(key, sizeof key, "coding/%s", names[i]);
    int n = read_data(0, key, 0, 0, data, sizeof data);
    if (n <= 0 || n > (int)sizeof data) { fprintf(stderr, "%s: not readable (%d)\n", names[i], n); bad = 1; continue; }
    printf("%s ", names[i]);
    for (int k = 0; k < n; k++) printf("%02x", data[k]);
    printf("\n");
  }
  end();
  printf("end\n");
  return bad;
}
