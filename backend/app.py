from __future__ import annotations

import os
import random
import socket
import threading
import time
from collections import Counter, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

try:
    from scapy.all import AsyncSniffer, raw
    from scapy.layers.inet import ICMP, IP, TCP, UDP
    from scapy.layers.inet6 import IPv6

    SCAPY_AVAILABLE = True
except Exception:
    AsyncSniffer = None
    ICMP = IP = TCP = UDP = IPv6 = None
    raw = bytes
    SCAPY_AVAILABLE = False


def utc_iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def get_local_addresses() -> set[str]:
    addresses = {"127.0.0.1", "::1"}
    hostname = socket.gethostname()

    try:
        for ip in socket.gethostbyname_ex(hostname)[2]:
            addresses.add(ip)
    except OSError:
        pass

    try:
        for family, _, _, _, sockaddr in socket.getaddrinfo(hostname, None):
            if family in {socket.AF_INET, socket.AF_INET6} and sockaddr:
                addresses.add(sockaddr[0].split("%")[0])
    except OSError:
        pass

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            addresses.add(probe.getsockname()[0])
    except OSError:
        pass

    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as probe:
            probe.connect(("2001:4860:4860::8888", 80))
            addresses.add(probe.getsockname()[0].split("%")[0])
    except OSError:
        pass

    return addresses


def classify_direction(source: str, destination: str, local_addresses: set[str]) -> str:
    source_local = source in local_addresses
    destination_local = destination in local_addresses

    if source_local and not destination_local:
        return "outbound"
    if destination_local and not source_local:
        return "inbound"
    if source_local and destination_local:
        return "internal"
    return "external"


@dataclass(slots=True)
class PacketRecord:
    captured_at: float
    timestamp: str
    source: str
    destination: str
    protocol: str
    source_port: int | None
    destination_port: int | None
    size: int
    direction: str

    def to_public(self) -> dict[str, object]:
        return {
            "timestamp": self.timestamp,
            "source": self.source,
            "destination": self.destination,
            "protocol": self.protocol,
            "source_port": self.source_port,
            "destination_port": self.destination_port,
            "size": self.size,
            "direction": self.direction,
        }


class DemoCaptureSource:
    def __init__(self, local_addresses: set[str]) -> None:
        self.local_addresses = [ip for ip in local_addresses if "." in ip and not ip.startswith("127.")]
        if not self.local_addresses:
            self.local_addresses = ["192.168.1.24"]
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._callback: Callable[[PacketRecord], None] | None = None
        self.remote_pool = [
            "1.1.1.1",
            "8.8.8.8",
            "20.189.173.1",
            "104.18.33.45",
            "151.101.1.69",
            "172.217.167.78",
        ]
        self.port_map = {
            "TCP": [80, 443, 22, 3389, 5173, 8000],
            "UDP": [53, 67, 68, 123, 443],
            "ICMP": [None],
        }

    def start(self, callback: Callable[[PacketRecord], None]) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._callback = callback
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def _run(self) -> None:
        assert self._callback is not None

        while not self._stop_event.is_set():
            protocol = random.choice(["TCP", "TCP", "UDP", "UDP", "ICMP"])
            direction = random.choice(["inbound", "outbound", "outbound", "internal"])
            local_ip = random.choice(self.local_addresses)
            remote_ip = random.choice(self.remote_pool)
            port_candidates = self.port_map[protocol]
            port = random.choice(port_candidates)

            if direction == "inbound":
                source = remote_ip
                destination = local_ip
            elif direction == "internal":
                source = local_ip
                destination = random.choice(self.local_addresses)
            else:
                source = local_ip
                destination = remote_ip

            packet = PacketRecord(
                captured_at=time.time(),
                timestamp=utc_iso_now(),
                source=source,
                destination=destination,
                protocol=protocol,
                source_port=random.randint(40000, 65000) if protocol in {"TCP", "UDP"} else None,
                destination_port=port,
                size=random.randint(64, 1514),
                direction=direction,
            )
            self._callback(packet)
            time.sleep(0.25)


class ScapyCaptureSource:
    def __init__(self, local_addresses: set[str]) -> None:
        self.local_addresses = local_addresses
        self._callback: Callable[[PacketRecord], None] | None = None
        self._sniffer: AsyncSniffer | None = None
        self._last_error: Exception | None = None

    def start(self, callback: Callable[[PacketRecord], None]) -> None:
        if self._sniffer is not None:
            return

        self._callback = callback
        self._last_error = None
        self._sniffer = AsyncSniffer(store=False, prn=self._handle_packet)
        self._sniffer.start()
        time.sleep(0.25)

        startup_error = self.pending_error()
        if startup_error is not None:
            self._sniffer = None
            raise RuntimeError(str(startup_error)) from startup_error

    def stop(self) -> None:
        sniffer = self._sniffer
        self._sniffer = None

        if sniffer is None:
            if self._last_error is not None:
                error = self._last_error
                self._last_error = None
                raise RuntimeError(str(error)) from error
            return

        try:
            sniffer.stop()
        except Exception as exc:
            self._last_error = exc
            raise RuntimeError(str(exc)) from exc

    def pending_error(self) -> Exception | None:
        if self._last_error is not None:
            return self._last_error

        if self._sniffer is None:
            return None

        error = getattr(self._sniffer, "exception", None)
        if error is not None:
            self._last_error = error
            return error

        return None

    def _handle_packet(self, packet: object) -> None:
        if self._callback is None:
            return

        source = "unknown"
        destination = "unknown"

        if packet.haslayer(IP):
            ip_layer = packet[IP]
            source = getattr(ip_layer, "src", source)
            destination = getattr(ip_layer, "dst", destination)
        elif packet.haslayer(IPv6):
            ip_layer = packet[IPv6]
            source = getattr(ip_layer, "src", source)
            destination = getattr(ip_layer, "dst", destination)
        else:
            return

        protocol = "OTHER"
        source_port = None
        destination_port = None

        if packet.haslayer(TCP):
            protocol = "TCP"
            source_port = int(getattr(packet[TCP], "sport", 0))
            destination_port = int(getattr(packet[TCP], "dport", 0))
        elif packet.haslayer(UDP):
            protocol = "UDP"
            source_port = int(getattr(packet[UDP], "sport", 0))
            destination_port = int(getattr(packet[UDP], "dport", 0))
        elif packet.haslayer(ICMP):
            protocol = "ICMP"

        record = PacketRecord(
            captured_at=time.time(),
            timestamp=utc_iso_now(),
            source=source,
            destination=destination,
            protocol=protocol,
            source_port=source_port,
            destination_port=destination_port,
            size=len(raw(packet)),
            direction=classify_direction(source, destination, self.local_addresses),
        )
        self._callback(record)


class PacketMonitor:
    def __init__(self) -> None:
        self.local_addresses = get_local_addresses()
        self._packets: deque[PacketRecord] = deque(maxlen=400)
        self._lock = threading.Lock()
        self._running = False
        self._requested_mode = self._normalise_mode(os.getenv("PACKET_ANALYSER_MODE", "demo"))
        self._capture_source = self._build_capture_source()
        self._capture_mode = "scapy" if isinstance(self._capture_source, ScapyCaptureSource) else "demo"
        self._notices: list[str] = []
        self._total_packets = 0
        self._total_bytes = 0
        self._started_at = time.time()
        self._session_started_packets = 0

        if not SCAPY_AVAILABLE:
            self._notices.append("Scapy is unavailable, so the dashboard is running in demo mode.")
        elif self._requested_mode == "demo":
            self._notices.append("The dashboard starts in demo mode by default. Switch to live capture when you are ready.")

    @staticmethod
    def _normalise_mode(value: str) -> str:
        mode = value.lower()
        if mode in {"demo", "live", "auto"}:
            return mode
        return "demo"

    def _build_capture_source(self) -> DemoCaptureSource | ScapyCaptureSource:
        requested_mode = self._requested_mode

        if requested_mode == "demo":
            return DemoCaptureSource(self.local_addresses)

        if SCAPY_AVAILABLE:
            return ScapyCaptureSource(self.local_addresses)

        return DemoCaptureSource(self.local_addresses)

    def start(self) -> None:
        if self._running:
            return

        self._capture_source = self._build_capture_source()
        self._capture_mode = "scapy" if isinstance(self._capture_source, ScapyCaptureSource) else "demo"
        self._started_at = time.time()
        self._session_started_packets = self._total_packets

        try:
            self._capture_source.start(self._ingest)
            self._running = True
            if self._requested_mode in {"live", "auto"} and self._capture_mode == "demo":
                self._notices.append(
                    "Live capture is not available on this system right now, so the dashboard is using demo traffic."
                )
        except Exception as exc:
            self._notices.append(
                f"Live capture could not start ({exc}). Falling back to demo data."
            )
            self._capture_source = DemoCaptureSource(self.local_addresses)
            self._capture_mode = "demo"
            self._capture_source.start(self._ingest)
            self._running = True

    def stop(self) -> None:
        if not self._running:
            return

        try:
            self._capture_source.stop()
        except Exception as exc:
            self._notices.append(f"Capture stopped after a live-capture error: {exc}")
        finally:
            self._running = False

    def set_mode(self, mode: str) -> None:
        requested_mode = self._normalise_mode(mode)
        if requested_mode == self._requested_mode and self._running:
            return

        was_running = self._running
        if was_running:
            self.stop()

        self._requested_mode = requested_mode

        if requested_mode == "demo":
            self._notices.append("Using demo packet traffic for dashboard visibility.")
        elif requested_mode == "live":
            self._notices.append("Attempting live capture. On Windows, run as Administrator and install Npcap if needed.")
        else:
            self._notices.append("Using automatic mode. The app will prefer live capture when available.")

        if was_running:
            self.start()

    def _ingest(self, packet: PacketRecord) -> None:
        with self._lock:
            self._packets.appendleft(packet)
            self._total_packets += 1
            self._total_bytes += packet.size

    def _refresh_capture_health(self) -> None:
        if not self._running or not isinstance(self._capture_source, ScapyCaptureSource):
            return

        error = self._capture_source.pending_error()
        if error is None:
            return

        self._notices.append(
            f"Live capture failed ({error}). Switched to demo traffic so the dashboard can keep updating."
        )

        try:
            self._capture_source.stop()
        except Exception:
            pass

        self._capture_source = DemoCaptureSource(self.local_addresses)
        self._capture_mode = "demo"
        self._capture_source.start(self._ingest)

    def status(self) -> dict[str, object]:
        self._refresh_capture_health()
        live_session_packets = self._total_packets - self._session_started_packets
        notices = list(self._notices[-3:])

        if (
            self._running
            and self._capture_mode == "scapy"
            and live_session_packets == 0
            and (time.time() - self._started_at) >= 6
        ):
            notices.append(
                "Live capture is active but no packets have appeared yet. Generate traffic, run as Administrator, or switch to demo traffic."
            )

        return {
            "running": self._running,
            "capture_mode": self._capture_mode,
            "requested_mode": self._requested_mode,
            "packet_count": self._total_packets,
            "byte_count": self._total_bytes,
            "notices": notices[-4:],
            "started_at": datetime.fromtimestamp(self._started_at, tz=timezone.utc).isoformat(timespec="seconds"),
            "local_addresses": sorted(self.local_addresses),
        }

    def recent_packets(self, limit: int = 40) -> list[dict[str, object]]:
        self._refresh_capture_health()
        with self._lock:
            return [packet.to_public() for packet in list(self._packets)[:limit]]

    def overview(self) -> dict[str, object]:
        self._refresh_capture_health()
        with self._lock:
            recent_packets = list(self._packets)

        protocol_counts = Counter(packet.protocol for packet in recent_packets)
        direction_counts = Counter(packet.direction for packet in recent_packets)
        top_talkers = Counter()
        minute_ago = time.time() - 60
        packets_last_minute = 0

        for packet in recent_packets:
            top_talkers[packet.source] += 1
            top_talkers[packet.destination] += 1
            if packet.captured_at >= minute_ago:
                packets_last_minute += 1

        protocol_breakdown = [
            {"label": label, "count": count}
            for label, count in protocol_counts.most_common()
        ]
        direction_breakdown = [
            {"label": label, "count": count}
            for label, count in direction_counts.most_common()
        ]
        talker_breakdown = [
            {"label": label, "count": count}
            for label, count in top_talkers.most_common(6)
        ]

        return {
            "summary": {
                "total_packets": self._total_packets,
                "total_bytes": self._total_bytes,
                "packets_last_minute": packets_last_minute,
                "active_mode": self._capture_mode,
            },
            "protocol_breakdown": protocol_breakdown,
            "direction_breakdown": direction_breakdown,
            "top_talkers": talker_breakdown,
            "recent_packets": [packet.to_public() for packet in recent_packets],
        }


monitor = PacketMonitor()


@asynccontextmanager
async def lifespan(_: Starlette):
    yield
    monitor.stop()


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"ok": True})


async def get_status(_: Request) -> JSONResponse:
    return JSONResponse(monitor.status())


async def get_overview(_: Request) -> JSONResponse:
    return JSONResponse(monitor.overview())


async def get_dashboard(_: Request) -> JSONResponse:
    return JSONResponse(
        {
            "status": monitor.status(),
            "overview": monitor.overview(),
        }
    )


async def get_packets(request: Request) -> JSONResponse:
    limit_value = request.query_params.get("limit", "50")

    try:
        limit = int(limit_value)
    except ValueError:
        return JSONResponse({"detail": "limit must be an integer"}, status_code=400)

    return JSONResponse({"items": monitor.recent_packets(max(1, min(limit, 400)))})


async def start_capture(_: Request) -> JSONResponse:
    monitor.start()
    return JSONResponse(monitor.status())


async def stop_capture(_: Request) -> JSONResponse:
    monitor.stop()
    return JSONResponse(monitor.status())


async def set_capture_mode(request: Request) -> JSONResponse:
    monitor.set_mode(request.path_params["mode"])
    return JSONResponse(monitor.status())


app = Starlette(
    debug=False,
    routes=[
        Route("/api/health", health),
        Route("/api/status", get_status),
        Route("/api/overview", get_overview),
        Route("/api/dashboard", get_dashboard),
        Route("/api/packets", get_packets),
        Route("/api/capture/start", start_capture, methods=["POST"]),
        Route("/api/capture/stop", stop_capture, methods=["POST"]),
        Route("/api/capture/mode/{mode}", set_capture_mode, methods=["POST"]),
    ],
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
