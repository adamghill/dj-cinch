import contextlib
import threading


class Workers:
    """
    Limits how many threads run Python code at the same time. More of them only
    wait for each other. A thread that waits for something else, like a command,
    doesn't count.
    """

    def __init__(self, limit):
        self._limit = limit
        self._running = 0
        self._condition = threading.Condition()

    def _add(self, count):
        with self._condition:
            self._running += count
            self._condition.notify()

    @contextlib.contextmanager
    def work(self):
        with self._condition:
            self._condition.wait_for(lambda: self._running < self._limit)
            self._running += 1
        _current.workers = self
        try:
            yield
        finally:
            _current.workers = None
            self._add(-1)


_current = threading.local()


@contextlib.contextmanager
def waiting():
    """
    Use this around code that waits for a command or the network, so the
    ``compress`` command can start another block in the meantime.
    """
    workers = getattr(_current, "workers", None)
    if workers is None:
        yield
        return
    workers._add(-1)
    try:
        yield
    finally:
        # This can exceed the limit for a moment. Waiting for a free place here
        # would be a deadlock if the thread holds a lock that the others need.
        workers._add(1)
