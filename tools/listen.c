/* listen FILE SECONDS MEGABYTES QUESTIONS: write down what the rest of the car tells iDrive. Runs in the car, see record_car.py; and
   in the emulator. It joins the blocks that BMW's programs listen to already: for vmostd that is one more reader, and nothing goes
   out to the car. But vmostd passes a function on only to programs that have asked for it (NOTES.md). So it asks "what is the value
   now?" (Get) for each function in QUESTIONS, a few per second: once, or again and again for a line that ends in "every SECONDS".
   These are values that BMW's code reads with Get too (questions.sh): to an action the same number would mean "abort". It sends
   nothing else, offers no block, and leaves out blocks of BMW's own programs and those that nobody reads. Only for a line with
   "every" it joins such a block too, and vmostd then tells the car that somebody listens: as when an app asks iDrive for the value.
   A line is: time -> block.instance.function.operation data, as in the emulator's car.log. Of blocks that BMW's own programs here
   offer, and of phone, contacts and messages, only the length is kept: they hold names, numbers and texts.
   Messages are written every 2 seconds, after a look at who offers what: so lines are not always in the order of their times. */
#include <dlfcn.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct { uint16_t address; uint8_t block, instance; uint16_t function; uint32_t operation; uint16_t length; const uint8_t *data; uint32_t channel; } Message;
typedef struct { uint8_t block, instance; uint16_t unused; int32_t program; } Entry;
enum { GET = 1, MOST_ENTRIES = 1024 }; /* what BMW's vmostctl leaves room for */

static int (*join)(uint8_t, uint8_t), (*leave)(uint8_t, uint8_t), (*readers)(Entry *, unsigned *), (*offers)(Entry *, unsigned *), (*send_message)(Message *);
static uint8_t joined[256][256], offered[256][256];
static volatile sig_atomic_t stop;
static FILE *out;
static long left;
static struct { unsigned b, k, f, every; double next; } question[2048]; /* every: seconds, 0 for once */
static unsigned waiting;
static struct { double time; uint8_t block, instance, operation; uint16_t function, length; unsigned at; } held[4096]; /* until look() has seen who offers what */
static uint8_t bytes[1 << 20];
static unsigned messages, used;

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void on_signal(int number) { (void)number; stop = 1; }

static void received(void *message, void *unused) {
  const Message *m = message;
  (void)unused;
  if (!m || stop || m->operation > 15 || m->length > 4096 || (m->length && !m->data)) return;
  if (messages == sizeof held / sizeof *held || used + m->length > sizeof bytes) { left -= fprintf(out, "%.3f too much at once, left out\n", now()); return; }
  held[messages].time = now(); held[messages].block = m->block; held[messages].instance = m->instance; held[messages].operation = m->operation;
  held[messages].function = m->function; held[messages].length = m->length; held[messages++].at = used;
  if (m->length) memcpy(bytes + used, m->data, m->length);
  used += m->length;
}

static void write_held(int sure) { /* sure: look() has just succeeded */
  for (unsigned n = 0; n < messages; n++) {
    unsigned b = held[n].block, k = held[n].instance;
    left -= fprintf(out, "%.3f -> %02x.%02x.%03x.%x", held[n].time, b, k, held[n].function, held[n].operation);
    if (!sure || offered[b][k] || b == 0x50 || b == 0x51 || b == 0x54) left -= fprintf(out, " (%u bytes)", held[n].length);
    else for (unsigned i = 0; i < held[n].length; i++) left -= fprintf(out, " %02x", bytes[held[n].at + i]);
    left -= fprintf(out, "\n");
  }
  messages = used = 0;
  if (left < 0) stop = 1;
}

static int look(void) { /* what is offered and read by now; join what is new */
  static Entry list[MOST_ENTRIES];
  unsigned n = 0;
  if (offers(list, &n) || n > MOST_ENTRIES) return -1;
  for (unsigned i = 0; i < n; i++) {
    uint8_t *known = &offered[list[i].block][list[i].instance];
    if (!*known) fprintf(out, "%.3f offered %02x.%02x\n", now(), list[i].block, list[i].instance);
    *known = 1;
  }
  n = 0;
  if (readers(list, &n) || n > MOST_ENTRIES) return -1;
  for (unsigned i = 0; i < n; i++) {
    uint8_t b = list[i].block, k = list[i].instance;
    if (joined[b][k] || b == 0xff || k == 0xff) continue; /* ff.ff would be "everything", and that would go out to the car */
    joined[b][k] = join(b, k) == 0;
    fprintf(out, "%.3f %s %02x.%02x\n", now(), joined[b][k] ? "joined" : "could not join", b, k);
  }
  for (unsigned i = 0; i < waiting; i++) {
    unsigned b = question[i].b, k = question[i].k;
    if (!question[i].every || joined[b][k] || offered[b][k]) continue;
    joined[b][k] = join(b, k) == 0;
    fprintf(out, "%.3f %s %02x.%02x, which nobody read\n", now(), joined[b][k] ? "joined" : "could not join", b, k);
  }
  return 0;
}

static void ask(void) { /* the next one whose turn it is; the others wait until somebody reads their block */
  for (unsigned i = 0; i < waiting; i++) {
    unsigned b = question[i].b, k = question[i].k, f = question[i].f;
    if (!joined[b][k] || offered[b][k] || now() < question[i].next) continue;
    int again = question[i].next > 0;
    if (question[i].every) question[i].next = now() + question[i].every;
    else question[i] = question[--waiting];
    Message m = {.address = 0xffff, .block = b, .instance = k, .function = f, .operation = GET};
    int bad = send_message(&m);
    if (!again || bad) fprintf(out, "%.3f asked %02x.%02x.%03x%s\n", now(), b, k, f, bad ? ": refused" : "");
    return;
  }
}

int main(int argc, char **argv) {
  FILE *questions = argc == 5 ? fopen(argv[4], "r") : NULL;
  if (!questions) return fprintf(stderr, "listen FILE SECONDS MEGABYTES QUESTIONS\n"), 2;
  char line[80];
  while (waiting < sizeof question / sizeof *question && fgets(line, sizeof line, questions)) {
    unsigned b, k, f, every = 0;
    if (sscanf(line, "%x.%x.%x every %u", &b, &k, &f, &every) < 3 || b >= 0xff || k >= 0xff || f <= 1 || f >= 0x1000) continue;
    question[waiting].b = b; question[waiting].k = k; question[waiting].f = f; question[waiting++].every = every;
  }
  void *lib = dlopen("libvmostclient.so.1", RTLD_NOW);
  if (!lib) lib = dlopen("/usr/local/lib/libvmostclient.so.1", RTLD_NOW);
  if (!lib) return fprintf(stderr, "%s\n", dlerror()), 1;
  int (*start)(void (*)(void *, void *), void *, int), (*descriptor)(int *), (*process)(void), (*end)(void);
  void *names[][2] = {{&start, "vmostConnect"}, {&descriptor, "vmostFileDescriptorGet"}, {&process, "vmostProcessMessages"}, {&end, "vmostDisconnect"},
    {&join, "vmostFblockShadowRegister"}, {&leave, "vmostFblockShadowDeregister"}, {&readers, "vmostGetRegisteredFblockShadows"}, {&offers, "vmostGetRegisteredFblocks"}, {&send_message, "vmostMostMsgSend"}};
  for (unsigned i = 0; i < sizeof names / sizeof *names; i++) {
    void *f = dlsym(lib, names[i][1]);
    if (!f) return fprintf(stderr, "no %s\n", (char *)names[i][1]), 1;
    memcpy(names[i][0], &f, sizeof f);
  }
  if (!(out = fopen(argv[1], "wx"))) return perror(argv[1]), 1;
  left = atol(argv[3]) << 20;
  signal(SIGTERM, on_signal); signal(SIGINT, on_signal); signal(SIGHUP, SIG_IGN);
  int fd = -1, bad = 0;
  if (start(received, NULL, 0) || descriptor(&fd) || fd < 0) return fprintf(stderr, "no connection to vmostd\n"), 1;
  fprintf(out, "%.3f started at %ld\n", now(), (long)time(NULL));
  double until = now() + atol(argv[2]), next = 0, next_question = now() + 3;
  while (!stop && !bad && now() < until) {
    if (now() >= next) { bad = look(); write_held(!bad); fflush(out); next = now() + 2; }
    if (!bad && now() >= next_question) { ask(); next_question = now() + 0.1; }
    struct pollfd p = {fd, POLLIN, 0};
    if (poll(&p, 1, 100) > 0) bad = bad || !(p.revents & POLLIN) || process();
  }
  write_held(!bad && !look());
  if (!bad) for (int i = 0; i < 65536; i++) if (joined[i >> 8][i & 255]) leave(i >> 8, i & 255);
  end();
  fprintf(out, "%.3f ended%s\n", now(), bad ? ": vmostd is gone" : left < 0 ? ": the file is full" : "");
  return fclose(out) || bad;
}
