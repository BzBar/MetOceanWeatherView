"""Weather reader by transport, not by DataFormat (SPEC 2.1)."""
from __future__ import annotations

from file_reader import FileReader
from input_reader import RawMessageReader
from serial_reader import SerialReader


def create_input_reader(settings, model, message_logger, publish) -> RawMessageReader:
    if settings.file is not None:
        return FileReader(settings.file, model, message_logger, publish)
    return SerialReader(settings.serial, model, message_logger, publish)
