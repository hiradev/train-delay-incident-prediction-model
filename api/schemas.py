# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Request and response shapes for the API (Task 5vi).

Pydantic checks every request before it reaches the model: an out-of-range
humidity or an unknown month is rejected with HTTP 422 instead of silently
producing a nonsense prediction.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

MONTHS = Literal["January", "February", "March", "April", "May", "June", "July",
                 "August", "September", "October", "November", "December"]
DAYS = Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PARTS_OF_DAY = Literal["Early Morning", "Morning", "Noon", "Evening", "Night", "Late Night"]


class StopRecord(BaseModel):
    """One train calling at one station: the same columns as the raw CSV (minus the target).

    Field constraints act as the input schema check at serving time: an
    out-of-range humidity or an unknown month is rejected with HTTP 422
    instead of silently producing a nonsense prediction.
    """

    origin: str = Field(..., min_length=2, examples=["KGX"])
    dest: str = Field(..., min_length=2, examples=["EDB"])
    location: str = Field(..., min_length=2, examples=["YRK"])
    dwell_time: Optional[float] = Field(None, ge=0, le=120, description="Minutes; may be missing")
    on_train_bookings: float = Field(..., ge=0)
    on_train_forecast: float = Field(..., ge=0)
    off_train_bookings: float = Field(..., ge=0)
    off_train_forecast: float = Field(..., ge=0)
    temp: float = Field(..., ge=-40, le=120)
    feels_like: float = Field(..., ge=-50, le=60)
    temp_min: float = Field(..., ge=-40, le=60)
    temp_max: float = Field(..., ge=-40, le=60)
    pressure: float = Field(..., ge=900, le=1100)
    humidity: float = Field(..., ge=0, le=100)
    wind_speed: float = Field(..., ge=0, le=80)
    rain_1h: float = Field(0.0, ge=0)
    snow_1h: float = Field(0.0, ge=0)
    clouds_all: float = Field(..., ge=0, le=100)
    weather_main: str = Field(..., examples=["Rain"])
    year: int = Field(..., ge=2000, le=2100)
    month: MONTHS
    day: DAYS
    location_hour: int = Field(..., ge=0, le=23)
    location_part_of_day: PARTS_OF_DAY
    origin_part_of_day: PARTS_OF_DAY
    dest_part_of_day: PARTS_OF_DAY
    train_route_id: str = Field(..., examples=["E"])
    train_service: int = Field(..., ge=0)
    train_class: str = "Azuma"
    train_amplitude_record: float = 0.0

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "origin": "KGX", "dest": "EDB", "location": "YRK", "dwell_time": 2.0,
                "on_train_bookings": 120.0, "on_train_forecast": 165.0,
                "off_train_bookings": 40.0, "off_train_forecast": 52.0,
                "temp": 6.5, "feels_like": 3.1, "temp_min": 5.9, "temp_max": 7.2,
                "pressure": 1002.0, "humidity": 91.0, "wind_speed": 7.4, "rain_1h": 1.2,
                "snow_1h": 0.0, "clouds_all": 100.0, "weather_main": "Rain", "year": 2024,
                "month": "November", "day": "Friday", "location_hour": 17,
                "location_part_of_day": "Evening", "origin_part_of_day": "Noon",
                "dest_part_of_day": "Night", "train_route_id": "E", "train_service": 23,
                "train_class": "Azuma", "train_amplitude_record": 0.0,
            }]
        }
    }


class PredictRequest(BaseModel):
    records: list[StopRecord] = Field(..., min_length=1, max_length=5000)


class Prediction(BaseModel):
    request_id: str
    probability: float
    prediction: int
    risk_band: str
    recommended_action: str


class PredictResponse(BaseModel):
    model_version: str
    decision_threshold: float
    predictions: list[Prediction]


class WhatIfRequest(BaseModel):
    record: StopRecord
