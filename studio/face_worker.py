"""Run the installed FaceFusion CLI with local model files only."""
import os
from pathlib import Path
import runpy
import sys

os.environ.update(OMP_NUM_THREADS="1", GRADIO_ANALYTICS_ENABLED="False",
                  HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_OFFLINE="1", DO_NOT_TRACK="1")


def init_cuda_driver():
    """Kaggle's Linux driver needs local IPC at cuInit, before the socket filter."""
    import ctypes as c
    driver = c.CDLL("libcuda.so.1")
    driver.cuInit.argtypes = [c.c_uint]
    driver.cuInit.restype = c.c_int
    code = driver.cuInit(0)
    if code:
        raise RuntimeError(f"CUDA driver initialization failed ({code})")
    return driver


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
    lib.seccomp_attr_set.argtypes = [c.c_void_p, c.c_int, c.c_uint32]
    lib.seccomp_rule_add.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint]
    lib.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    lib.seccomp_load.argtypes = lib.seccomp_release.argtypes = [c.c_void_p]
    lib.seccomp_release.restype = None
    allow, denied = 0x7fff0000, 0x00050000 | errno.EPERM
    context = lib.seccomp_init(allow)
    if not context:
        raise RuntimeError("Could not initialise local-only rendering")
    try:
        # Apply the same rules to any helper threads created by cuInit.
        SCMP_FLTATR_CTL_TSYNC = 4
        if lib.seccomp_attr_set(context, SCMP_FLTATR_CTL_TSYNC, 1):
            raise RuntimeError("Cannot synchronize offline rendering rules")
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


def prepare_worker(cuda):
    driver = init_cuda_driver() if cuda and sys.platform.startswith("linux") else None
    deny_new_sockets()
    sys.addaudithook(no_network)
    return driver


def guard_silent_audio(audio):
    """Avoid division by zero in FaceFusion 3.9.2 for an all-silent timing track."""
    prepare = audio.prepare_audio

    def safe_prepare(samples):
        mono = samples.mean(axis=1) if samples.ndim > 1 else samples
        if not mono.any():
            return mono
        return prepare(mono)

    audio.prepare_audio = safe_prepare


def check_cuda(ort):
    # Merely listing a provider does not prove the driver or cuDNN can load.
    # Run a tiny 2x2 convolution and explicitly reject CPU fallback.
    if "CUDAExecutionProvider" not in ort.get_available_providers():
        raise RuntimeError("CUDAExecutionProvider unavailable")
    ort.preload_dlls(directory="")
    import numpy as np
    from onnx import TensorProto, helper
    x = helper.make_tensor_value_info("x", TensorProto.FLOAT, [1, 1, 2, 2])
    y = helper.make_tensor_value_info("y", TensorProto.FLOAT, [1, 1, 1, 1])
    weights = helper.make_tensor("w", TensorProto.FLOAT, [1, 1, 2, 2], [1.0] * 4)
    conv = helper.make_node("Conv", ["x", "w"], ["y"], kernel_shape=[2, 2])
    graph = helper.make_graph([conv], "cuda_check", [x], [y], [weights])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=8)
    options = ort.SessionOptions()
    options.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
    session = ort.InferenceSession(model.SerializeToString(), sess_options=options,
                                   providers=["CUDAExecutionProvider"])
    value = session.run(None, {"x": np.ones((1, 1, 2, 2), dtype=np.float32)})[0]
    if session.get_providers()[0] != "CUDAExecutionProvider" or value.item() != 4:
        raise RuntimeError("CUDA inference failed")


if __name__ == "__main__":
    cuda = "--check-cuda" in sys.argv or "cuda" in sys.argv[1:]
    try:
        _driver = prepare_worker(cuda)
    except (OSError, RuntimeError) as exc:
        print("DERS_CUDA_FAILED" if cuda else "DERS_OFFLINE_FAILED", str(exc), file=sys.stderr)
        sys.exit(1)
    root = Path.cwd()
    sys.path.insert(0, str(root))
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    if cuda:
        try:
            check_cuda(onnxruntime)
        except Exception as exc:
            print("DERS_CUDA_FAILED", type(exc).__name__, file=sys.stderr)
            sys.exit(1)
        if "--check-cuda" in sys.argv:
            print("FaceFusion CUDA OK")
            sys.exit(0)
    from facefusion import choices
    if "lip_syncer" in sys.argv[1:]:
        from facefusion import audio
        guard_silent_audio(audio)

    # Disable the upstream CLI's provider pings and automatic downloads.
    # Local integrity checks and all content checks still run as usual.
    for provider in choices.download_provider_set.values():
        provider["urls"] = []
    runpy.run_path(str(root / "facefusion.py"), run_name="__main__")
