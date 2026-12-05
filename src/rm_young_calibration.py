"""RM Young calibration engine (SPEC 4.1.3)."""
from __future__ import annotations

from dataclasses import replace
from typing import Optional

from config import CalibrationChannel, MetCalibrationConfig, WindSensorConfig
from gust_processor import GustProcessor
from pressure_correction import correct_pressure
from weather_snapshot import WeatherSnapshot


def apply(value: Optional[float], channel: CalibrationChannel) -> Optional[float]:
    return 0.0 if not channel.enabled or value is None else (value + channel.constant) * channel.factor


def apply_direction(value: Optional[float], channel: CalibrationChannel, heading: float) -> float:
    if not channel.enabled or value is None:
        return 0.0
    return (((value + channel.constant) * channel.factor) + heading + 360) % 360


class RMYoungCalibrationEngine:
    def __init__(self) -> None:
        self._gusts = GustProcessor()  # kept across calls: 2-minute window

    def calibrate(self, weather: WeatherSnapshot, met_calibration: MetCalibrationConfig,
                  wind_sensor: WindSensorConfig, external_heading: float = 0.0) -> WeatherSnapshot:
        cal = met_calibration
        # Gusts are windowed raw values, not multiplied by the speed factor.
        gust1, gust2 = self._gusts.process(weather.observed_at, weather.wind_gust_1, weather.wind_gust_2)
        pressure = correct_pressure(apply(weather.pressure, cal.pressure), cal.pressure.enabled,
                                    cal.pressure_height)
        return replace(
            weather,
            wind_speed_1=apply(weather.wind_speed_1, cal.wind_speed_1),
            wind_direction_1=apply_direction(weather.wind_direction_1, cal.wind_direction_1, external_heading),
            wind_gust_1=gust1,
            wind_speed_2=apply(weather.wind_speed_2, cal.wind_speed_2),
            wind_direction_2=apply_direction(weather.wind_direction_2, cal.wind_direction_2, external_heading),
            wind_gust_2=gust2,
            temperature=apply(weather.temperature, cal.temperature),
            humidity=apply(weather.humidity, cal.humidity),
            pressure=pressure,
            rainfall=apply(weather.rainfall, cal.rainfall),
        )
