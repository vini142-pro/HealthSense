"""Pluggable emergency providers: NotificationProvider, PlacesProvider, AmbulanceProvider."""

from __future__ import annotations

import base64
import math
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from urllib.parse import quote_plus

import httpx

from app.config import get_settings


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance between two lat/lng coordinates in kilometers."""
    radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(radius_km * c, 2)


def resolve_region_numbers(region: str | None) -> tuple[str, str, str]:
    """Return normalized (region_code, primary_emergency_number, ambulance_number)."""
    code = (region or "IN").strip().upper()
    if code in ("IN", "INDIA"):
        return "IN", "112", "108"
    if code in ("US", "USA", "CA", "CANADA"):
        return "US", "911", "911"
    if code in ("UK", "GB"):
        return "UK", "999", "999"
    return "GLOBAL", "112", "112"


@dataclass(frozen=True)
class DispatchResult:
    """Result of notifying one saved emergency contact."""

    status: str
    provider: str
    channel: str
    detail: str


class NotificationProvider(ABC):
    """Interface for SMS / WhatsApp / Voice emergency contact alerting."""

    @abstractmethod
    def send_alert(self, *, to_e164: str, channel: str, message: str) -> DispatchResult:
        """Dispatch an urgent medical alert to a single emergency contact."""


class MockNotificationProvider(NotificationProvider):
    """Deterministic local development provider recording alerts safely in memory."""

    def send_alert(self, *, to_e164: str, channel: str, message: str) -> DispatchResult:
        return DispatchResult(
            status="sent_mock",
            provider="mock",
            channel=channel,
            detail=f"Mock {channel.upper()} alert queued to {to_e164[:4]}****{to_e164[-3:]}",
        )


class TwilioNotificationProvider(NotificationProvider):
    """Production Twilio REST adapter supporting SMS, WhatsApp, and automated Voice calls."""

    def __init__(
        self,
        *,
        account_sid: str,
        auth_token: str,
        from_phone: str,
        whatsapp_from: str,
    ) -> None:
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_phone = from_phone
        self.whatsapp_from = whatsapp_from

    def send_alert(self, *, to_e164: str, channel: str, message: str) -> DispatchResult:
        if not self.account_sid or not self.auth_token or not self.from_phone:
            return DispatchResult(
                status="skipped_unconfigured",
                provider="twilio",
                channel=channel,
                detail="Twilio credentials missing; configure TWILIO_* in .env.",
            )

        auth_raw = f"{self.account_sid}:{self.auth_token}".encode("utf-8")
        headers = {
            "Authorization": f"Basic {base64.b64encode(auth_raw).decode('ascii')}",
        }
        try:
            with httpx.Client(timeout=8.0) as client:
                if channel == "call":
                    url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Calls.json"
                    twiml = f"<Response><Say language='en-IN'>{message}</Say></Response>"
                    resp = client.post(
                        url,
                        headers=headers,
                        data={"To": to_e164, "From": self.from_phone, "Twiml": twiml},
                    )
                else:
                    url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
                    sender = (
                        f"whatsapp:{self.whatsapp_from or self.from_phone}"
                        if channel == "whatsapp"
                        else self.from_phone
                    )
                    target = f"whatsapp:{to_e164}" if channel == "whatsapp" else to_e164
                    resp = client.post(
                        url,
                        headers=headers,
                        data={"To": target, "From": sender, "Body": message},
                    )
            if 200 <= resp.status_code < 300:
                return DispatchResult(
                    status="sent_twilio",
                    provider="twilio",
                    channel=channel,
                    detail="Dispatched via Twilio API",
                )
            return DispatchResult(
                status="failed",
                provider="twilio",
                channel=channel,
                detail=f"Twilio returned HTTP {resp.status_code}",
            )
        except Exception:
            return DispatchResult(
                status="failed",
                provider="twilio",
                channel=channel,
                detail="Network error contacting Twilio REST API",
            )


@dataclass(frozen=True)
class HospitalCandidate:
    """Nearest hospital / emergency department entry."""

    name: str
    address: str
    phone: str
    distance_km: float
    directions_url: str
    has_emergency: bool
    source: str
    is_demo: bool


class PlacesProvider(ABC):
    """Interface for locating nearby emergency hospitals."""

    @abstractmethod
    def find_nearest_er(
        self, *, lat: float | None, lng: float | None, region: str, limit: int = 3
    ) -> list[HospitalCandidate]:
        """Return nearest hospitals sorted by distance."""


class MockPlacesProvider(PlacesProvider):
    """Realistic regional ER hospital fallback when live Maps/OSM is disabled or offline."""

    _INDIA_SEEDS = [
        ("AIIMS Emergency & Trauma Centre", "Sri Aurobindo Marg, Ansari Nagar", "+91-11-26588500", 0.012, 0.010),
        ("Apollo Emergency Care 24x7", "Main Arterial Road, Emergency Wing", "+91-11-26925858", -0.018, 0.022),
        ("Fortis Critical Care Hospital", "Sector B, Pocket 1, Emergency Gate", "+91-11-42776222", 0.027, -0.016),
        ("City Government General ER", "Central Hospital Circle", "108", -0.031, -0.025),
    ]
    _US_SEEDS = [
        ("Metro General Emergency Dept", "450 Medical Center Pkwy", "+1-800-555-0191", 0.014, 0.009),
        ("St. Jude Regional Trauma Center", "1200 Health Plaza Dr", "+1-800-555-0144", -0.021, 0.018),
        ("Mercy Urgent & ER Hospital", "880 Oakridge Ave", "+1-800-555-0177", 0.029, -0.014),
    ]

    def find_nearest_er(
        self, *, lat: float | None, lng: float | None, region: str, limit: int = 3
    ) -> list[HospitalCandidate]:
        code, _, _ = resolve_region_numbers(region)
        base_lat = lat if lat is not None else (28.5672 if code == "IN" else 37.7749)
        base_lng = lng if lng is not None else (77.2100 if code == "IN" else -122.4194)
        seeds = self._INDIA_SEEDS if code == "IN" else self._US_SEEDS

        results: list[HospitalCandidate] = []
        for name, addr, phone, d_lat, d_lng in seeds:
            h_lat = base_lat + d_lat
            h_lng = base_lng + d_lng
            dist = haversine_km(base_lat, base_lng, h_lat, h_lng)
            results.append(
                HospitalCandidate(
                    name=name,
                    address=addr,
                    phone=phone,
                    distance_km=dist,
                    directions_url=f"https://www.google.com/maps/dir/?api=1&destination={h_lat:.5f},{h_lng:.5f}",
                    has_emergency=True,
                    source="demo_fallback",
                    is_demo=True,
                )
            )
        results.sort(key=lambda item: item.distance_km)
        return results[:limit]


class OsmPlacesProvider(PlacesProvider):
    """OpenStreetMap Overpass query with automatic fallback to MockPlacesProvider."""

    def __init__(self) -> None:
        self._fallback = MockPlacesProvider()

    def find_nearest_er(
        self, *, lat: float | None, lng: float | None, region: str, limit: int = 3
    ) -> list[HospitalCandidate]:
        if lat is None or lng is None:
            return self._fallback.find_nearest_er(lat=lat, lng=lng, region=region, limit=limit)

        query = (
            f"[out:json][timeout:6];"
            f"(node['amenity'='hospital'](around:12000,{lat},{lng});"
            f"way['amenity'='hospital'](around:12000,{lat},{lng}););"
            f"out center 10;"
        )
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.post(
                    "https://overpass-api.de/api/interpreter",
                    data={"data": query},
                )
            resp.raise_for_status()
            elements = resp.json().get("elements", [])
            hospitals: list[HospitalCandidate] = []
            for el in elements:
                tags = el.get("tags", {})
                name = tags.get("name")
                if not name:
                    continue
                h_lat = el.get("lat") or el.get("center", {}).get("lat")
                h_lng = el.get("lon") or el.get("center", {}).get("lon")
                if h_lat is None or h_lng is None:
                    continue
                dist = haversine_km(lat, lng, float(h_lat), float(h_lng))
                phone = tags.get("phone") or tags.get("contact:phone") or "Not listed"
                addr = tags.get("addr:full") or tags.get("addr:street") or "Nearby Emergency Hospital"
                hospitals.append(
                    HospitalCandidate(
                        name=str(name),
                        address=str(addr),
                        phone=str(phone),
                        distance_km=dist,
                        directions_url=f"https://www.google.com/maps/dir/?api=1&destination={float(h_lat):.5f},{float(h_lng):.5f}",
                        has_emergency=(tags.get("emergency", "yes").lower() != "no"),
                        source="openstreetmap",
                        is_demo=False,
                    )
                )
            if hospitals:
                hospitals.sort(key=lambda item: (not item.has_emergency, item.distance_km))
                return hospitals[:limit]
        except Exception:
            pass
        return self._fallback.find_nearest_er(lat=lat, lng=lng, region=region, limit=limit)


class GooglePlacesProvider(PlacesProvider):
    """Google Places Nearby Search adapter with MockPlacesProvider fallback."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self._fallback = MockPlacesProvider()

    def find_nearest_er(
        self, *, lat: float | None, lng: float | None, region: str, limit: int = 3
    ) -> list[HospitalCandidate]:
        if not self.api_key or lat is None or lng is None:
            return self._fallback.find_nearest_er(lat=lat, lng=lng, region=region, limit=limit)
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(
                    "https://maps.googleapis.com/maps/api/place/nearbysearch/json",
                    params={
                        "location": f"{lat},{lng}",
                        "rankby": "distance",
                        "type": "hospital",
                        "keyword": "emergency",
                        "key": self.api_key,
                    },
                )
            resp.raise_for_status()
            rows = resp.json().get("results", [])
            hospitals: list[HospitalCandidate] = []
            for row in rows[:limit]:
                loc = row.get("geometry", {}).get("location", {})
                h_lat = float(loc.get("lat", lat))
                h_lng = float(loc.get("lng", lng))
                name = str(row.get("name") or "Emergency Hospital")
                place_id = row.get("place_id", "")
                hospitals.append(
                    HospitalCandidate(
                        name=name,
                        address=str(row.get("vicinity") or "Emergency Department"),
                        phone="Call local directory",
                        distance_km=haversine_km(lat, lng, h_lat, h_lng),
                        directions_url=(
                            f"https://www.google.com/maps/search/?api=1&query={quote_plus(name)}&query_place_id={place_id}"
                            if place_id
                            else f"https://www.google.com/maps/dir/?api=1&destination={h_lat:.5f},{h_lng:.5f}"
                        ),
                        has_emergency=True,
                        source="google_places",
                        is_demo=False,
                    )
                )
            if hospitals:
                return hospitals
        except Exception:
            pass
        return self._fallback.find_nearest_er(lat=lat, lng=lng, region=region, limit=limit)


@dataclass(frozen=True)
class SimulatedAmbulanceDispatch:
    """Simulated ambulance response clearly marked as Demo."""

    dispatch_id: str
    is_demo: bool
    demo_badge: str
    eta_minutes: int
    vehicle_label: str
    status: str
    status_updates: list[str]
    emergency_call_number: str


class AmbulanceProvider(ABC):
    """Pluggable interface so a real EMS/ambulance CAD API can replace the simulator."""

    @abstractmethod
    def request_ambulance(
        self,
        *,
        lat: float | None,
        lng: float | None,
        region: str,
    ) -> SimulatedAmbulanceDispatch:
        """Request ambulance dispatch and return tracking/ETA info."""


class MockAmbulanceProvider(AmbulanceProvider):
    """Simulated ambulance dispatcher clearly labeled Demo – not a real dispatch."""

    def request_ambulance(
        self,
        *,
        lat: float | None,
        lng: float | None,
        region: str,
    ) -> SimulatedAmbulanceDispatch:
        code, _, ambulance_num = resolve_region_numbers(region)
        vehicle = f"ALS-{code}-DEMO-{ambulance_num}"
        loc_note = f"near ({lat:.3f}, {lng:.3f})" if (lat is not None and lng is not None) else "at your approximate area"
        return SimulatedAmbulanceDispatch(
            dispatch_id=f"demo-amb-{str(uuid.uuid4())[:8]}",
            is_demo=True,
            demo_badge="Demo – not a real dispatch",
            eta_minutes=8,
            vehicle_label=vehicle,
            status="en_route_simulated",
            status_updates=[
                "Demo request logged (not connected to real 108/911 dispatch).",
                f"Simulated unit {vehicle} assigned {loc_note}.",
                "Simulated ETA: 8 minutes. Tap the emergency call button to dial real EMS.",
            ],
            emergency_call_number=ambulance_num,
        )


def get_notification_provider() -> NotificationProvider:
    settings = get_settings()
    if settings.notification_provider == "twilio":
        return TwilioNotificationProvider(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token,
            from_phone=settings.twilio_from_phone,
            whatsapp_from=settings.twilio_whatsapp_from,
        )
    return MockNotificationProvider()


def get_places_provider() -> PlacesProvider:
    settings = get_settings()
    if settings.places_provider == "google_places":
        return GooglePlacesProvider(settings.google_places_api_key)
    if settings.places_provider == "osm":
        return OsmPlacesProvider()
    return MockPlacesProvider()


def get_ambulance_provider() -> AmbulanceProvider:
    return MockAmbulanceProvider()
