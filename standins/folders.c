/* 32-bit programs in QEMU can't list folders on this PC's disk: its 64-bit positions don't fit, so readdir fails
   and the folder looks empty. This version leaves the position out; nothing here uses it. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <string.h>

static void copy(struct dirent *to, const struct dirent64 *from) {
  to->d_ino = (ino_t)from->d_ino; to->d_off = 0; to->d_reclen = sizeof *to; to->d_type = from->d_type;
  strncpy(to->d_name, from->d_name, sizeof to->d_name - 1); to->d_name[sizeof to->d_name - 1] = 0;
}

struct dirent *readdir(DIR *folder) {
  static __thread struct dirent entry;
  const struct dirent64 *found = readdir64(folder);
  if (!found) return NULL;
  copy(&entry, found);
  return &entry;
}

int readdir_r(DIR *folder, struct dirent *entry, struct dirent **result) {
  int before = errno; errno = 0; *result = NULL;
  const struct dirent64 *found = readdir64(folder);
  int error = found ? 0 : errno;
  errno = before;
  if (found) { copy(entry, found); *result = entry; }
  return error;
}
