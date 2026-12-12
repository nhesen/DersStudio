"""Run the installed FaceFusion CLI with local model files only."""
import os
from pathlib import Path
import runpy
import sys

os.environ.update(OMP_NUM_THREADS="1", GRADIO_ANALYTICS_ENABLED="False",
                  HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_OFFLINE="1", DO_NOT_TRACK="1")


def deny_new_sockets():
    """When libseccomp is available, also restrict native libraries in this child."""
    if not sys.platform.startswith("linux"):
        return
    import ctypes as c
    import errno
    try:
        lib = c.CDLL("libseccomp.so.2")
    except OSError:
        return
    lib.seccomp_init.argtypes = [c.c_uint32]
    lib.seccomp_init.restype = c.c_void_p
    lib.seccomp_rule_add.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint]
    lib.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    lib.seccomp_load.argtypes = lib.seccomp_release.argtypes = [c.c_void_p]
    lib.seccomp_release.restype = None
    allow, denied = 0x7fff0000, 0x00050000 | errno.EPERM
    context = lib.seccomp_init(allow)
    if not context:
        raise RuntimeError("Could not initialise local-only rendering")
    try:
        for name in (b"socket", b"connect"):
            number = lib.seccomp_syscall_resolve_name(name)
            if number < 0 or lib.seccomp_rule_add(context, denied, number, 0):
                raise RuntimeError("Cannot restrict network sockets")
        if lib.seccomp_load(context):
            raise RuntimeError("Cannot apply offline rendering rules")
    finally:
        lib.seccomp_release(context)


def no_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise PermissionError("Local video processing only")


if __name__ == "__main__":
    deny_new_sockets()
    sys.addaudithook(no_network)
    root = Path.cwd()
    sys.path.insert(0, str(root))
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    from facefusion import choices

    # Disable the upstream CLI's provider pings and automatic downloads.
    # Local integrity checks and all content checks still run as usual.
    for provider in choices.download_provider_set.values():
        provider["urls"] = []
    runpy.run_path(str(root / "facefusion.py"), run_name="__main__")
