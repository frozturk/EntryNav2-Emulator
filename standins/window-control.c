/* Stand-in for BMW's LayerManagerControl, which programs run to place their windows: passes the words on to show-all.c. */
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
int main(int argc, char **argv) {
  struct sockaddr_un to = {.sun_family = AF_UNIX, .sun_path = "/run/windows"}; char text[8192] = ""; int s = socket(AF_UNIX, SOCK_STREAM, 0); ssize_t n; size_t all = 0;
  for (int i = 1; i < argc; i++) { if (strlen(text) + strlen(argv[i]) + 2 > sizeof text) return 1; strcat(strcat(text, argv[i]), " "); }
  if (connect(s, (struct sockaddr *)&to, sizeof to) || write(s, text, strlen(text)) < 0 || shutdown(s, SHUT_WR)) { perror("windows"); return 1; }
  while ((n = read(s, text, sizeof text)) > 0) { if (write(1, text, n) < 0) return 1; all += n; }
  return all ? 0 : 1; }
