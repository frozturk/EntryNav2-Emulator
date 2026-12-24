// BMW's Bluetooth software talks to its chip over a serial port. This connects a pretend serial port to the PC's own
// Bluetooth adapter: bridge HCI_NUMBER FILE_FOR_PORT_NAME LOG. Commands for one maker's chip (group 0x3f) never reach the
// adapter, they are answered here with "done".
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

struct hci_address { unsigned short family, device, channel; };
enum { HCI = 1, USER_CHANNEL = 1, COMMAND = 1, ACL = 2, SCO = 3, EVENT = 4 };
static FILE *log_file;

static void note(const char *way, const uint8_t *p, size_t n) {
	struct timespec t; clock_gettime(CLOCK_REALTIME, &t);
	fprintf(log_file, "%ld.%03ld %s", (long)t.tv_sec, t.tv_nsec / 1000000, way);
	// the start is enough to follow what happens; contents of calls, music and contacts stay out of the log
	size_t most = p[0] == ACL ? 13 : p[0] == SCO ? 4 : 40;
	// a pairing key or PIN doesn't belong in a log either
	if ((p[0] == COMMAND && n > 2 && p[2] == 4 && (p[1] == 0x0b || p[1] == 0x0d)) || (p[0] == EVENT && n > 1 && p[1] == 0x18)) most = 4;
	for (size_t i = 0; i < n && i < most; i++) fprintf(log_file, " %02x", p[i]);
	fprintf(log_file, n > most ? " ... %zu\n" : "\n", n);
}

static void put(int fd, const uint8_t *p, size_t n) {
	while (n) {
		ssize_t k = write(fd, p, n);
		if (k > 0) { p += k; n -= (size_t)k; continue; }
		if (k < 0 && (errno == EAGAIN || errno == EINTR)) { struct pollfd w = {fd, POLLOUT, 0}; poll(&w, 1, 100); continue; }
		perror("write"); return;
	}
}

// length of the packet at p, 0 if more bytes are needed, -1 if it isn't one
static long packet(const uint8_t *p, size_t n) {
	size_t all;
	if (p[0] == COMMAND || p[0] == SCO) { if (n < 4) return 0; all = 4u + p[3]; }
	else if (p[0] == ACL) { if (n < 5) return 0; all = 5u + p[3] + 256u * p[4]; }
	else return -1;
	return all <= n ? (long)all : 0;
}

int main(int argc, char **argv) {
	if (argc != 4) return 2;
	log_file = fopen(argv[3], "w"); if (!log_file) { perror(argv[3]); return 1; }
	setvbuf(log_file, 0, _IOLBF, 0);
	int radio = socket(AF_BLUETOOTH, SOCK_RAW | SOCK_CLOEXEC, HCI);
	struct hci_address a = {AF_BLUETOOTH, (unsigned short)atoi(argv[1]), USER_CHANNEL};
	if (radio < 0 || bind(radio, (struct sockaddr *)&a, sizeof a)) { perror("Bluetooth adapter"); return 1; }
	int port = posix_openpt(O_RDWR | O_NOCTTY | O_CLOEXEC), keep;
	if (port < 0 || grantpt(port) || unlockpt(port)) { perror("serial port"); return 1; }
	keep = open(ptsname(port), O_RDWR | O_NOCTTY | O_CLOEXEC); // stays open, so the port survives BMW's side closing it
	struct termios t; tcgetattr(keep, &t); cfmakeraw(&t); tcsetattr(keep, TCSANOW, &t);
	if (chmod(ptsname(port), 0666)) perror("chmod");
	FILE *f = fopen(argv[2], "w"); if (!f) { perror(argv[2]); return 1; }
	fprintf(f, "%s\n", ptsname(port)); fclose(f);
	static uint8_t in[70000], out[70000]; size_t have = 0;
	for (;;) {
		struct pollfd w[2] = {{port, POLLIN, 0}, {radio, POLLIN, 0}};
		if (poll(w, 2, -1) < 0) { if (errno == EINTR) continue; perror("poll"); return 1; }
		if (w[1].revents) {
			ssize_t n = read(radio, out, sizeof out);
			if (n <= 0) { perror("Bluetooth adapter gone"); return 1; }
			note("<", out, (size_t)n); put(port, out, (size_t)n);
		}
		if (w[0].revents & POLLIN) {
			ssize_t n = read(port, in + have, sizeof in - have);
			if (n > 0) have += (size_t)n;
			size_t at = 0;
			while (at < have) {
				long k = packet(in + at, have - at);
				if (k < 0) { fprintf(log_file, "skipped %02x\n", in[at]); at++; continue; }
				if (!k) break;
				uint8_t *p = in + at; note(">", p, (size_t)k);
				if (p[0] == COMMAND && p[2] >> 2 == 0x3f) {
					uint8_t done[] = {EVENT, 0x0e, 4, 1, p[1], p[2], 0};
					note("(answered here)", done, sizeof done); put(port, done, sizeof done);
				} else put(radio, p, (size_t)k);
				at += (size_t)k;
			}
			memmove(in, in + at, have -= at);
		}
	}
}
