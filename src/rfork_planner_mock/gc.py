from __future__ import annotations

import threading
import time
from typing import Optional

from rfork_planner_mock.store import Store


class HeartbeatGc:
    def __init__(self, store: Store, sweep_interval_sec: int) -> None:
        self._store = store
        self._sweep_interval_sec = max(sweep_interval_sec, 1)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="rfork-heartbeat-gc", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def _run(self) -> None:
        while not self._stop.is_set():
            self._store.gc_stale_seeds()
            time.sleep(self._sweep_interval_sec)
