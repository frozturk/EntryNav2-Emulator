// Sound from BMW's own programs: their sound library (with asound.conf next to this file) starts this and writes the samples
// to it; it passes them to pc-sound.py. to-speakers NAME
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

int main(int argc, char **argv) {
	struct sockaddr_un to = {.sun_family = AF_UNIX, .sun_path = "/run/pc-sound"};
	char data[4096], line[96]; ssize_t n; int small = 8192, s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (s < 0 || connect(s, (struct sockaddr *)&to, sizeof to)) { perror("pc-sound"); return 1; }
	setsockopt(s, SOL_SOCKET, SO_SNDBUF, &small, sizeof small); fcntl(0, F_SETPIPE_SZ, 16384); // short queues: the sound isn't late
	snprintf(line, sizeof line, "44100 2 100 %.40s\n", argc > 1 ? argv[1] : "iDrive");
	if (send(s, line, strlen(line), MSG_NOSIGNAL) < 0) return 1;
	while ((n = read(0, data, sizeof data)) > 0) for (ssize_t at = 0; at < n;) {
		ssize_t k = send(s, data + at, (size_t)(n - at), MSG_NOSIGNAL); if (k <= 0) return 1; at += k; }
	return 0;
}
