"""Execute one bounded PX4 SITL mission, using live MAVSDK telemetry."""

import asyncio
import math
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing
from functools import partial
from time import monotonic
from typing import Any

from aeroforge.domain.uav import MissionInputs
from aeroforge.uav_runner.evidence import EvidenceWriter

_EARTH_RADIUS_M = 6_371_000
_SAMPLE_INTERVAL_S = 0.1
_ADDRESS = "udpin://0.0.0.0:14540"


def _coordinates(position: Any) -> tuple[float, float]:
    return float(position.latitude_deg), float(position.longitude_deg)


def _destination(home: Any, north: float, east: float) -> tuple[float, float]:
    lat, lon = map(math.radians, _coordinates(home))
    bearing = math.atan2(east, north)
    arc = math.hypot(north, east) / _EARTH_RADIUS_M
    target_lat = math.asin(math.sin(lat) * math.cos(arc) + math.cos(lat) * math.sin(arc) * math.cos(bearing))
    target_lon = lon + math.atan2(
        math.sin(bearing) * math.sin(arc) * math.cos(lat),
        math.cos(arc) - math.sin(lat) * math.sin(target_lat),
    )
    return math.degrees(target_lat), (math.degrees(target_lon) + 180) % 360 - 180


def _distance(position: Any, lat: float, lon: float) -> float:
    from_lat, from_lon = map(math.radians, _coordinates(position))
    to_lat, to_lon = math.radians(lat), math.radians(lon)
    a = math.sin((to_lat - from_lat) / 2) ** 2
    a += math.cos(from_lat) * math.cos(to_lat) * math.sin((to_lon - from_lon) / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(min(1, a)))


def _position_data(position: Any) -> dict[str, float] | None:
    if position is None:
        return None
    lat, lon = _coordinates(position)
    return {"lat": lat, "lon": lon, "absolute_alt_m": float(position.absolute_altitude_m)}


async def _wait(condition: Callable[[], bool]) -> None:
    while not condition():
        await asyncio.sleep(0.05)


class Flight:
    def __init__(self, drone: Any, write_telemetry: EvidenceWriter) -> None:
        self.drone = drone
        self.write_telemetry = write_telemetry
        self.values: dict[str, Any] = {}
        self.tasks: list[asyncio.Task[None]] = []
        self.home: Any = None
        self.started_at = monotonic()

    async def connect(self) -> None:
        await self.drone.connect(system_address=_ADDRESS)
        async with aclosing(self.drone.core.connection_state()) as states:
            async for state in states:
                if state.is_connected:
                    return
        raise RuntimeError("MAVSDK connection stream ended before connecting")

    async def prepare(self) -> None:
        telemetry = self.drone.telemetry
        for name in (
            "position", "position_velocity_ned", "health", "home", "armed", "in_air",
            "flight_mode", "landed_state", "battery",
        ):
            self.tasks.append(asyncio.create_task(self._subscribe(name, getattr(telemetry, name)())))
        self.tasks.append(asyncio.create_task(self._sample()))
        await telemetry.set_rate_position(10)
        await telemetry.set_rate_position_velocity_ned(10)

        def healthy() -> bool:
            health = self.values.get("health")
            return bool(
                health is not None and health.is_global_position_ok and health.is_home_position_ok
                and getattr(health, "is_armable", True)
                and "home" in self.values and "position" in self.values
                and "position_velocity_ned" in self.values and self.values.get("in_air") is False
                and getattr(self.values.get("landed_state"), "name", None) == "ON_GROUND"
            )

        await _wait(healthy)
        self.home = self.values["home"]
        self._write_sample()

    async def arm(self) -> None:
        """Arm, retrying only PX4 preflight denials (EKF/sensors still settling), bounded."""
        for attempt in range(4):
            try:
                await self.drone.action.arm()
                return
            except Exception as exc:  # mavsdk ActionError; imported lazily
                if "COMMAND_DENIED" not in str(exc) or attempt == 3:
                    raise
                await asyncio.sleep(4)

    async def takeoff(self, alt_m: float) -> None:
        await self.drone.action.set_takeoff_altitude(alt_m)
        await self.drone.action.takeoff()
        await _wait(lambda: bool(
            self.values.get("in_air") and self.values["position"].relative_altitude_m >= alt_m - 0.5
        ))
        self._write_sample()

    async def navigate(self, north: float, east: float, alt_m: float) -> None:
        lat, lon = _destination(self.home, north, east)
        altitude = self.home.absolute_altitude_m + alt_m
        await self.drone.action.goto_location(lat, lon, altitude, float("nan"))
        await _wait(lambda: math.hypot(
            _distance(self.values["position"], lat, lon),
            self.values["position"].absolute_altitude_m - altitude,
        ) <= 1.5)
        self._write_sample()

    async def return_home(self) -> None:
        await self.drone.action.return_to_launch()
        await _wait(lambda: (
            getattr(self.values.get("landed_state"), "name", None) == "ON_GROUND"
            and self.values.get("in_air") is False
            and self.values.get("armed") is False
        ))
        self._write_sample()

    async def fly(
        self, inputs: MissionInputs,
        step: Callable[[str, float, Callable[[], Awaitable[None]]], Awaitable[None]],
    ) -> None:
        await step("connect", 45, self.connect)
        await step("health", 45, self.prepare)
        await step("arm", 25, self.arm)
        await step("takeoff", 35, lambda: self.takeoff(inputs.takeoff_alt_m))
        await step("cruise_speed", 10, lambda: self.drone.action.set_current_speed(inputs.cruise_speed_mps))
        north, east = 0.0, 0.0
        for index, waypoint in enumerate(inputs.waypoints, 1):
            distance = math.hypot(waypoint.north_m - north, waypoint.east_m - east)
            north, east = waypoint.north_m, waypoint.east_m
            await step(
                f"waypoint_{index}", 20 + 1.5 * distance / inputs.cruise_speed_mps,
                partial(self.navigate, north, east, inputs.takeoff_alt_m),
            )
        await step("return_to_launch", 90, self.return_home)

    def check(self) -> None:
        for task in self.tasks:
            if task.done():
                task.result()

    async def close(self) -> None:
        for task in self.tasks:
            task.cancel()
        try:
            async with asyncio.timeout(3):
                await asyncio.gather(*self.tasks, return_exceptions=True)
        finally:
            stop_server = getattr(self.drone, "_stop_mavsdk_server", None)
            if callable(stop_server):
                stop_server()

    def ground_truth(self) -> dict[str, object]:
        final = self.values.get("position")
        return {
            "home_position": _position_data(self.home),
            "final_position": _position_data(final),
            "distance_to_home_m": (
                _distance(final, *_coordinates(self.home)) if final is not None and self.home is not None else None
            ),
        }

    async def _subscribe(self, name: str, stream: AsyncIterator[Any]) -> None:
        async for value in stream:
            if name in {"position", "home"}:
                coordinates: tuple[float, ...] = (*_coordinates(value), value.absolute_altitude_m)
                if name == "position":
                    coordinates += (value.relative_altitude_m,)
                if not all(map(math.isfinite, coordinates)):
                    continue
            self.values[name] = value
        raise RuntimeError(f"MAVSDK telemetry stream ended: {name}")

    async def _sample(self) -> None:
        while True:
            self._write_sample()
            await asyncio.sleep(_SAMPLE_INTERVAL_S)

    def _write_sample(self) -> None:
        now = monotonic()
        position = self.values.get("position")
        pv = self.values.get("position_velocity_ned")
        local = pv.position if pv is not None else None
        velocity = pv.velocity if pv is not None else None
        sample = {
            "t": now - self.started_at,
            "monotonic_s": now,
            "lat": getattr(position, "latitude_deg", None),
            "lon": getattr(position, "longitude_deg", None),
            "rel_alt": getattr(position, "relative_altitude_m", None),
            "north": getattr(local, "north_m", None),
            "east": getattr(local, "east_m", None),
            "down": getattr(local, "down_m", None),
            "vx": getattr(velocity, "north_m_s", None),
            "vy": getattr(velocity, "east_m_s", None),
            "vz": getattr(velocity, "down_m_s", None),
            "armed": self.values.get("armed"),
            "in_air": self.values.get("in_air"),
            "flight_mode": getattr(self.values.get("flight_mode"), "name", None),
            "landed_state": getattr(self.values.get("landed_state"), "name", None),
            "battery": getattr(self.values.get("battery"), "remaining_percent", None),
        }
        self.write_telemetry({
            key: None if isinstance(value, float) and not math.isfinite(value) else value
            for key, value in sample.items()
        })
