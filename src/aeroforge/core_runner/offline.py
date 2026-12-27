"""Fail closed if the child process cannot disable networking on Linux."""

import ctypes as c
import errno


def restrict_network() -> None:
    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = c.c_void_p
    lib.seccomp_rule_add.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint]
    lib.seccomp_load.argtypes = lib.seccomp_release.argtypes = [c.c_void_p]
    ctx = lib.seccomp_init(0x7FFF0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError("Cannot initialize seccomp")
    try:
        for name in (b"socket", b"socketpair", b"connect", b"sendto", b"sendmsg", b"io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name)
            if number < 0 or lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, number, 0):
                raise RuntimeError(f"Cannot disable {name!r}")
        if lib.seccomp_load(ctx):
            raise RuntimeError("Cannot enforce offline execution")
    finally:
        lib.seccomp_release(ctx)
