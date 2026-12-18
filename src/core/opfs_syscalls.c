#include <emscripten.h>
#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>

extern int
syscall_syncify(__externref_t promise);

// 0 means the standard Emscripten syscall can handle the operation.
// 1 means an asynchronous OPFS operation was selected.
// A negative value is an errno. Check for a suspender before starting I/O.
EM_JS(int,
      select_live_opfs,
      (int fd, const char* path, int destfd, const char* dest, int op),
      {
        const fs = Module.API.liveOPFS;
        if (!fs || !fs.select(fd, path, destfd, dest, op)) {
          return 0;
        }
        if (!Module.validSuspender.value) {
          return -fs.unsupported;
        }
        return 1;
      });

EM_JS(__externref_t,
      run_live_opfs,
      (int fd,
       const char* path,
       int destfd,
       const char* dest,
       int op,
       int flags,
       int mode),
      {
        return Module.API.liveOPFS.run(fd, path, destfd, dest, op, flags, mode);
      });

// Keep in sync with Operation in src/js/fs/live-opfs.ts.
enum
{
  LIVE_OPEN,
  LIVE_STAT,
  LIVE_READDIR,
  LIVE_MKDIR,
  LIVE_REMOVE,
  LIVE_RENAME,
  LIVE_TRUNCATE,
};

static int
prepare(int fd,
        const char* path,
        int destfd,
        const char* dest,
        int op,
        int flags,
        int mode,
        int* result)
{
  int selected = select_live_opfs(fd, path, destfd, dest, op);
  if (selected == 0) {
    return 0;
  }
  *result =
    selected < 0
      ? selected
      : syscall_syncify(run_live_opfs(fd, path, destfd, dest, op, flags, mode));
  return 1;
}

extern int
__real___syscall_openat(int, const char*, int, const int*);
extern int
__real___syscall_stat64(const char*, void*);
extern int
__real___syscall_lstat64(const char*, void*);
extern int
__real___syscall_chdir(const char*);
extern int
__real___syscall_newfstatat(int, const char*, void*, int);
extern int
__real___syscall_getdents64(int, void*, unsigned int);
extern int
__real___syscall_mkdirat(int, const char*, int);
extern int
__real___syscall_unlinkat(int, const char*, int);
extern int
__real___syscall_rmdir(const char*);
extern int
__real___syscall_faccessat(int, const char*, int, int);
extern int
__real___syscall_renameat(int, const char*, int, const char*);
extern int
__real___syscall_truncate64(const char*, int64_t);

int
__wrap___syscall_openat(int fd, const char* path, int flags, const int* mode)
{
  int result;
  if (prepare(fd, path, 0, NULL, LIVE_OPEN, flags, mode ? *mode : 0, &result)) {
    return result;
  }
  return __real___syscall_openat(fd, path, flags, mode);
}

int
__wrap___syscall_stat64(const char* path, void* buf)
{
  int result;
  if (prepare(AT_FDCWD, path, 0, NULL, LIVE_STAT, 0, 0, &result) &&
      result < 0) {
    return result;
  }
  return __real___syscall_stat64(path, buf);
}

int
__wrap___syscall_lstat64(const char* path, void* buf)
{
  int result;
  if (prepare(AT_FDCWD, path, 0, NULL, LIVE_STAT, 0, 0, &result) &&
      result < 0) {
    return result;
  }
  return __real___syscall_lstat64(path, buf);
}

int
__wrap___syscall_newfstatat(int fd, const char* path, void* buf, int flags)
{
  int result;
  if (path && *path && prepare(fd, path, 0, NULL, LIVE_STAT, 0, 0, &result) &&
      result < 0) {
    return result;
  }
  return __real___syscall_newfstatat(fd, path, buf, flags);
}

int
__wrap___syscall_chdir(const char* path)
{
  int result;
  if (prepare(AT_FDCWD, path, 0, NULL, LIVE_STAT, 0, 0, &result) &&
      result < 0) {
    return result;
  }
  return __real___syscall_chdir(path);
}

int
__wrap___syscall_getdents64(int fd, void* buf, unsigned int size)
{
  int result;
  if (prepare(fd, NULL, 0, NULL, LIVE_READDIR, 0, 0, &result) && result < 0) {
    return result;
  }
  return __real___syscall_getdents64(fd, buf, size);
}

int
__wrap___syscall_mkdirat(int fd, const char* path, int mode)
{
  int result;
  if (prepare(fd, path, 0, NULL, LIVE_MKDIR, 0, mode, &result)) {
    return result;
  }
  return __real___syscall_mkdirat(fd, path, mode);
}

int
__wrap___syscall_unlinkat(int fd, const char* path, int flags)
{
  int result;
  if (prepare(fd, path, 0, NULL, LIVE_REMOVE, flags, 0, &result)) {
    return result;
  }
  return __real___syscall_unlinkat(fd, path, flags);
}

int
__wrap___syscall_rmdir(const char* path)
{
  int result;
  if (prepare(AT_FDCWD, path, 0, NULL, LIVE_REMOVE, AT_REMOVEDIR, 0, &result)) {
    return result;
  }
  return __real___syscall_rmdir(path);
}

int
__wrap___syscall_faccessat(int fd, const char* path, int mode, int flags)
{
  int result;
  if (prepare(fd, path, 0, NULL, LIVE_STAT, 0, 0, &result) && result < 0) {
    return result;
  }
  return __real___syscall_faccessat(fd, path, mode, flags);
}

int
__wrap___syscall_renameat(int oldfd,
                          const char* oldpath,
                          int newfd,
                          const char* newpath)
{
  int result;
  if (prepare(oldfd, oldpath, newfd, newpath, LIVE_RENAME, 0, 0, &result)) {
    return result;
  }
  return __real___syscall_renameat(oldfd, oldpath, newfd, newpath);
}

int
__wrap___syscall_truncate64(const char* path, int64_t size)
{
  int result;
  uint64_t bits = (uint64_t)size;
  if (prepare(AT_FDCWD,
              path,
              0,
              NULL,
              LIVE_TRUNCATE,
              (int)(uint32_t)bits,
              (int)(bits >> 32),
              &result)) {
    return result;
  }
  return __real___syscall_truncate64(path, size);
}
