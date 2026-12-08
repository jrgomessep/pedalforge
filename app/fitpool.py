"""Worker processes for the CAB fit ("IR no lugar de um CAB").

The fit is 48 independent least-squares restarts. Threads don't help (the GIL), processes do:
~6 s in one process, ~1.3 s spread over 8 once the processes are up. The pool is created once and
warmed in the background when the CAB page opens, so the first IR doesn't pay the start-up
(each process imports numpy/scipy). The result is identical to the serial fit.

Fits are also kept on disk (settings.DIR/cab_fits, see core.fit_cab): an IR already fitted
comes back in milliseconds, on any CAB, in any session."""
import os
import threading
from concurrent.futures import ProcessPoolExecutor

from . import settings

CACHE_DIR = settings.DIR / "cab_fits"
WORKERS = max(1, min(8, (os.cpu_count() or 2) - 1))

_pool = None
_lock = threading.Lock()


def _one_thread():
    """Worker start: one BLAS thread each (processes x BLAS threads can run out of memory)."""
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"


def _ready():
    import g3_cab_fit  # noqa: F401  (loads numpy/scipy in the worker)
    return True


def get():
    """The shared pool, or None when processes can't be started (the fit then runs serially)."""
    global _pool
    with _lock:
        if _pool is None and WORKERS > 1:
            try:
                _pool = ProcessPoolExecutor(WORKERS, initializer=_one_thread)
            except (OSError, NotImplementedError):
                return None
        return _pool


def warm():
    """Starts the processes and has each import the fit, without waiting."""
    pool = get()
    if pool is not None:
        for _ in range(WORKERS):
            pool.submit(_ready)


def shutdown():
    global _pool
    with _lock:
        if _pool is not None:
            _pool.shutdown(wait=False, cancel_futures=True)
            _pool = None
