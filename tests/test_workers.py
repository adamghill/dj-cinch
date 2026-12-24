import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from django.core.files.storage import Storage
from django.test import SimpleTestCase

from dj_assets.offline.workers import Workers, waiting
from tests.test_offline_command import OfflineProjectTestCase


class Peak:
    """Counts how many threads are inside at the same time."""

    def __init__(self):
        self.lock, self.active, self.most = threading.Lock(), 0, 0

    def __enter__(self):
        with self.lock:
            self.active += 1
            self.most = max(self.most, self.active)

    def __exit__(self, *args):
        with self.lock:
            self.active -= 1


class WaitingTestCase(SimpleTestCase):
    def run_jobs(self, job, limit=2, threads=8):
        workers = Workers(limit)

        def run():
            with workers.work():
                job()

        with ThreadPoolExecutor(threads) as pool:
            for future in [pool.submit(run) for _ in range(threads)]:
                future.result(timeout=10)
        self.assertEqual(workers._running, 0)

    def test_work_is_limited(self):
        peak = Peak()

        def job():
            with peak:
                time.sleep(0.01)

        self.run_jobs(job)
        self.assertEqual(peak.most, 2)

    def test_waiting_does_not_count(self):
        # Passes only if all 8 threads wait at the same time
        barrier = threading.Barrier(8, timeout=5)

        def job():
            with waiting():
                barrier.wait()

        self.run_jobs(job)

    def test_waiting_with_a_lock_is_no_deadlock(self):
        lock = threading.Lock()

        def job():
            with lock:
                with waiting():
                    time.sleep(0.001)

        self.run_jobs(job, limit=1)

    def test_an_error_gives_the_place_back(self):
        def job():
            with self.assertRaises(ValueError), waiting():
                raise ValueError

        self.run_jobs(job)

    def test_outside_of_the_command(self):
        with waiting():
            pass


class RemoteStorage(Storage):
    peak = Peak()

    def save(self, name, content, max_length=None):
        with self.peak:
            time.sleep(0.05)
        return name

    def exists(self, name):
        return False

    def url(self, name):
        return "/static/" + name


class DefaultWorkersTestCase(OfflineProjectTestCase):
    def test_remote_storage(self):
        for i in range(8):
            self.write(
                f"page{i}.html",
                f"{{% compress js %}}<script>a({i})</script>{{% endcompress %}}",
            )
        RemoteStorage.peak = Peak()
        with (
            patch("dj_assets.base.Compressor.storage", RemoteStorage()),
            patch("dj_assets.management.commands.compress.os.cpu_count", lambda: 8),
        ):
            count, _ = self.compress()
        self.assertEqual(count, 8)
        self.assertGreater(RemoteStorage.peak.most, 4)
