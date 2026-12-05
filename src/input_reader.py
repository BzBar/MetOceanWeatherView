"""Reader thread base classes; RawMessageReader feeds the weather pipeline (SPEC 2.2, 2.3, 2.5)."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Callable, Optional


class ThreadedReader:
    """One daemon thread per reader; stop() sets the event and joins (SPEC 2.3)."""
    thread_name = "metrtgen2-reader"
    join_timeout = 2.0

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name=self.thread_name, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(self.join_timeout)

    def _run(self) -> None:
        raise NotImplementedError


class RawMessageReader(ThreadedReader):
    """Line source for the active (weather) sensor; subclasses implement _read_loop."""
    thread_name = "metrtgen2-input-reader"

    def __init__(self, model, message_logger, publish: Callable[[str], None]) -> None:
        super().__init__()
        self.model = model
        self.message_logger = message_logger
        self._publish = publish

    def _set_connected(self) -> None:
        self.model.set_connection_status("connected")
        self.message_logger.log_transport("connected")

    def emit_raw_message(self, raw: str) -> None:
        received_at = datetime.now(timezone.utc)
        self.model.publish_raw_message(raw, received_at)
        self.message_logger.log_raw_message(raw, received_at)
        self._publish(raw)

    def _run(self) -> None:
        try:
            self._read_loop()
        except Exception as exc:  # no automatic reconnect (SPEC 2.5)
            self.model.set_error(str(exc))
            self.message_logger.log_transport("error", str(exc))
        else:
            self.model.set_connection_status("stopped")
            self.message_logger.log_transport("stopped")

    def _read_loop(self) -> None:
        raise NotImplementedError
