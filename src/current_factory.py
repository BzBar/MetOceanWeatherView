"""Build the Current reader for a `current_source` section (SPEC 4.2, 5.4)."""
from __future__ import annotations

from config import SensorConfig
from current_adcp import (DataFormat, NotVerifiedError, derive_setup, extract_frames, make_assembler,
                          make_parser)
from current_reader import CurrentSourceReader, ListFrameSource, SerialFrameSource
from raw_log_file import RawLogFile

_SUPPORTED = {"AWAC": DataFormat.AWAC, "CONTINENTAL": DataFormat.CONTINENTAL}


def create_current_reader(sensor: SensorConfig, settings, model, message_logger) -> CurrentSourceReader:
    name = sensor.data_format.strip().upper()
    if name not in _SUPPORTED:
        if name in DataFormat.__members__:
            raise NotVerifiedError(f"Current DataFormat {name} is not verified")
        raise ValueError(f"[{sensor.section}] unsupported Current DataFormat {sensor.data_format!r}")
    fmt = _SUPPORTED[name]
    a = settings.adcp
    setup = derive_setup(a.head_depth, a.blanking, a.bin_size, a.number_of_bins)
    parser = make_parser(fmt)
    if sensor.file is not None:
        frames = extract_frames(fmt, sensor.file.path.read_bytes(), setup)
        source = ListFrameSource(frames, sensor.file.replay_interval_ms / 1000, sensor.file.loop)
    elif sensor.serial is not None:
        raw_log = RawLogFile(sensor.data_format, sensor.section) if sensor.log_raw else None  # PORT only
        source = SerialFrameSource(sensor.serial, make_assembler(fmt, setup), raw_log)
    else:
        raise ValueError(f"[{sensor.section}] Current reader needs a FILE or PORT source")
    return CurrentSourceReader(source, parser, setup, model, message_logger)
