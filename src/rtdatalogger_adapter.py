"""Never-raising wrapper around one `Chevron.MetOcean.LogData` instance (SPEC 8.1, 8.2)."""
from __future__ import annotations

import time

from rtdatalogger_host import create_instance, load_logdata_type, log_mode_value


class RtDataLoggerAdapter:
    def __init__(self, folder, url, client_id, location_id, version, logging_dir, logging_mode, *,
                 type_loader=load_logdata_type, create=create_instance, to_log_mode=log_mode_value,
                 clock=time.monotonic, sleep=time.sleep) -> None:
        self._folder, self._url, self._client_id = folder, url, client_id
        self._location_id, self._version = location_id, version
        self._logging_dir, self._logging_mode = logging_dir, logging_mode
        self._type_loader, self._create, self._to_log_mode = type_loader, create, to_log_mode
        self._clock, self._sleep = clock, sleep
        self._instance = None
        self.state = "DISABLED" if not folder else "STOPPED"
        self.last_error = None
        self.last_invoke = None

    def start(self) -> bool:
        if self.state == "READY":
            return True
        if self.state == "DISABLED":
            return False
        try:
            logdata_type = self._type_loader(self._folder)
            instance = self._create(logdata_type)
            # Order matters: LoggingDir last (its setter creates the folder and writes the version line).
            instance.WebSvcURL = self._url
            instance.ClientID = self._client_id
            instance.LocationID = int(self._location_id)
            instance.LoggingMode = self._to_log_mode(logdata_type, self._logging_mode)
            instance.MetOceanVersion = self._version
            instance.LoggingDir = str(self._logging_dir)
        except Exception as exc:
            self.last_error = f"start: {exc}"
            self.state = "FAILED"
            return False
        self._instance = instance
        self.state = "READY"
        return True

    def invoke(self, method: str, *args) -> bool:
        if self.state != "READY":
            return False
        self.last_invoke = self._clock()  # before the call: the DLL may already have started its thread
        try:
            getattr(self._instance, method)(*args)
        except Exception as exc:
            self.last_error = f"{method}: {exc}"
            return False
        return True

    def stop(self, grace: float = 15.0) -> None:
        instance, self._instance = self._instance, None
        if instance is None:
            return
        # The DLL transmit thread is foreground and dies with the process: give it the grace period.
        if self.last_invoke is not None:
            remaining = grace - (self._clock() - self.last_invoke)
            if remaining > 0:
                self._sleep(remaining)
        try:
            instance.Dispose()
        except Exception:
            pass  # Dispose throws NullReferenceException when AIS timers never existed (SPEC 8.1)
        self.state = "STOPPED"
