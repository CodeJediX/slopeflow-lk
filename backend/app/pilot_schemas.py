from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints


DeviceID = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
EventID = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,96}$")]
Location = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
BroadcastText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
SINHALA_SCRIPT = "[\u0d85-\u0dc6]"
TAMIL_SCRIPT = "[\u0b85-\u0bb9]"


class StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Heartbeat(StrictPayload):
    device_id: DeviceID


class Telemetry(Heartbeat):
    event_id: EventID


class FloodTelemetry(Telemetry):
    water_level_cm: float = Field(ge=0, le=3000)
    threshold_pct: float = Field(ge=0, le=500)
    secondary_sensor_triggered: bool = False
    camera_snapshot_url: str | None = Field(default=None, max_length=500, pattern=r"^https://[^\s]+$")


class LandslideTelemetry(Telemetry):
    axis_x: float = Field(ge=-32, le=32)
    axis_y: float = Field(ge=-32, le=32)
    axis_z: float = Field(ge=-32, le=32)
    tilt_delta_deg: float = Field(ge=0, le=180)
    soil_moisture_pct: float = Field(ge=0, le=100)


class Profile(StrictPayload):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    district: Location
    town: Location
    push_token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4096)] | None = None


class PushToken(StrictPayload):
    push_token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4096)]


class Preview(StrictPayload):
    warning_id: int = Field(gt=0)


class TranslateBroadcast(Preview):
    message: BroadcastText


class BroadcastTranslations(StrictPayload):
    sinhala: BroadcastText = Field(pattern=SINHALA_SCRIPT)
    tamil: BroadcastText = Field(pattern=TAMIL_SCRIPT)


class Dispatch(Preview):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    message: BroadcastText
    translations: BroadcastTranslations | None = None


class ManualTownAlert(StrictPayload):
    device_id: DeviceID
    event_id: EventID
    kind: Literal["custom", "evacuation"]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    message: BroadcastText
    translations: BroadcastTranslations
    authority_reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""


class Simulation(Heartbeat):
    state: Literal["DRY", "NORMAL", "SLIGHTLY_ABOVE_THRESHOLD", "WAY_ABOVE_THRESHOLD",
                   "NO_SLIDE", "MODERATE_SLIDE", "MAJOR_LANDSLIDE"]
    event_id: EventID


class Connectivity(Heartbeat):
    online: bool
