from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

API_BASE = "https://b2c-www.redefine.pl/rpc"
WARSAW = ZoneInfo("Europe/Warsaw")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

PACKAGE_SETS = {
    "pelny": ("cp_xs", "cp_s", "cp_m", "cp_l"),
    "katalog": ("cp_l",),
}

PACKAGE_LABELS = {
    "pelny": "pełny pakiet L (XS + S + M + L)",
    "katalog": "sam katalog L Netia GO",
}


class NetiaApiError(RuntimeError):
    pass


def channel_to_snapshot(channel: Channel) -> dict[str, Any]:
    return {
        "id": channel.id,
        "title": channel.title,
        "genres": list(channel.genres),
        "logo": channel.logo,
    }


def channel_from_snapshot(row: dict[str, Any]) -> Channel:
    return Channel(
        id=str(row["id"]),
        title=str(row["title"]),
        genres=tuple(str(genre) for genre in row.get("genres") or []),
        logo=row.get("logo"),
        raw=row,
    )


def load_channel_snapshot(path: Path) -> dict[str, list[Channel]]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        scope: [channel_from_snapshot(row) for row in rows]
        for scope, rows in (data.get("scopes") or {}).items()
    }


def save_channel_snapshot(path: Path, scopes: dict[str, list[Channel]]) -> bool:
    content = json.dumps(
        {
            "scopes": {
                scope: [channel_to_snapshot(channel) for channel in channels]
                for scope, channels in scopes.items()
            }
        },
        ensure_ascii=False,
        indent=1,
    ) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8", newline="\n")
    return True


def merge_channels(snapshot: list[Channel], live: list[Channel]) -> list[Channel]:
    live_by_id = {channel.id: channel for channel in live}
    merged = [live_by_id.pop(channel.id, channel) for channel in snapshot]
    return merged + list(live_by_id.values())


@dataclass(frozen=True)
class Channel:
    id: str
    title: str
    genres: tuple[str, ...]
    logo: str | None
    raw: dict[str, Any]


@dataclass(frozen=True)
class Program:
    id: str
    title: str
    description: str
    start: datetime
    end: datetime
    live: bool
    catch_up: bool
    raw: dict[str, Any]


class NetiaClient:
    """Minimalny klient publicznego RPC używanego przez go.netia.pl."""

    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout
        self._context_token: str | None = None

    def _headers(self, use_context: bool) -> dict[str, str]:
        headers = {
            "accept": "application/json",
            "User-Agent": USER_AGENT,
            "X-User-Agent-Data-Portal": "netiago2",
            "X-User-Agent-Data-Device-Type": "pc",
            "X-User-Agent-Data-Application": "browser",
            "X-User-Agent-Data-Player": "html",
            "X-User-Agent-Data-Build": "1",
            "X-User-Agent-Data-Os": "windows",
            "X-User-Agent-Data-Os-Info": USER_AGENT,
        }
        if use_context and self._context_token:
            headers["X-Client-Context-Token"] = self._context_token
        return headers

    def rpc(
        self,
        namespace: str,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        use_context: bool = True,
    ) -> Any:
        params = params or {}
        encoded_params = base64.b64encode(
            json.dumps(params, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).decode("ascii")
        query = urllib.parse.urlencode(
            {"id": 1, "method": method, "params": encoded_params}
        )
        namespace_path = urllib.parse.quote(namespace.strip("/"), safe="/")
        url = f"{API_BASE}/{namespace_path}/?{query}"
        request = urllib.request.Request(url, headers=self._headers(use_context))

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as exc:
            raise NetiaApiError(f"HTTP {exc.code} dla {namespace}/{method}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise NetiaApiError(f"Błąd połączenia dla {namespace}/{method}: {exc}") from exc

        if payload.get("error"):
            raise NetiaApiError(f"RPC {namespace}/{method}: {payload['error']}")
        if "result" not in payload:
            raise NetiaApiError(f"RPC {namespace}/{method}: brak pola result")
        return payload["result"]

    def connect(self) -> None:
        self._context_token = self.rpc(
            "system", "getClientContextToken", {}, use_context=False
        )

    def package_info(self, package: str = "cp_l") -> dict[str, Any]:
        return self.rpc(
            "navigation",
            "getProduct",
            {"product": {"id": package, "type": "multiple", "subType": "packet"}},
        )

    def all_channels(self) -> list[dict[str, Any]]:
        channels: list[dict[str, Any]] = []
        offset = 0
        limit = 200
        while True:
            page = self.rpc(
                "navigation",
                "getTvChannels",
                {"offset": offset, "limit": limit, "filters": []},
            )
            results = page.get("results") or []
            channels.extend(results)
            offset += len(results)
            total = int(page.get("total") or len(channels))
            if not results or offset >= total:
                return channels

    @staticmethod
    def _logo(raw: dict[str, Any]) -> str | None:
        gallery = raw.get("gallery") or []

        def acceptable(image: dict[str, Any]) -> bool:
            src = image.get("src") or ""
            return src.startswith("https://")

        transparent = [
            image
            for image in gallery
            if acceptable(image)
            and (image.get("customParams") or {}).get("backgroundEffect") == "transparent"
        ]
        for image in transparent:
            if (image.get("aspect") or {}).get("width") == 16:
                return image.get("src")
        if transparent:
            return transparent[0].get("src")
        for image in gallery:
            if acceptable(image):
                return image.get("src")
        return None

    @classmethod
    def normalize_channel(cls, raw: dict[str, Any]) -> Channel:
        return Channel(
            id=str(raw.get("id") or ""),
            title=str(raw.get("title") or raw.get("name") or "Nieznany kanał"),
            genres=tuple(str(x) for x in (raw.get("genres") or []) if x),
            logo=cls._logo(raw),
            raw=raw,
        )

    @staticmethod
    def _grant_tags(raw: dict[str, Any]) -> set[str]:
        return set((raw.get("grantExpression") or "").split("+"))

    @classmethod
    def channel_in_package(cls, raw: dict[str, Any], package: str) -> bool:
        tags = cls._grant_tags(raw)
        return f"sub_base:{package}" in tags or f"pos:multiple_packet:{package}" in tags

    def channels_for_scope(
        self, scope: str, rows: list[dict[str, Any]] | None = None
    ) -> list[Channel]:
        packages = PACKAGE_SETS[scope]
        result: list[Channel] = []
        seen: set[str] = set()
        for raw in self.all_channels() if rows is None else rows:
            if raw.get("mediaType") != "tv" or raw.get("published") is not True:
                continue
            if not any(self.channel_in_package(raw, package) for package in packages):
                continue
            channel = self.normalize_channel(raw)
            if channel.id and channel.id not in seen:
                seen.add(channel.id)
                result.append(channel)
        return result

    def channels_by_scope(self) -> dict[str, list[Channel]]:
        rows = self.all_channels()
        return {scope: self.channels_for_scope(scope, rows) for scope in PACKAGE_SETS}

    @staticmethod
    def parse_program(raw: dict[str, Any]) -> Program | None:
        try:
            start = datetime.fromisoformat(str(raw["startTime"]).replace("Z", "+00:00"))
            end = datetime.fromisoformat(str(raw["endTime"]).replace("Z", "+00:00"))
        except (KeyError, TypeError, ValueError):
            return None
        if end <= start:
            return None
        return Program(
            id=str(raw.get("id") or ""),
            title=str(raw.get("title") or "Bez tytułu"),
            description=str(raw.get("description") or ""),
            start=start,
            end=end,
            live=raw.get("live") is True,
            catch_up=raw.get("catchUp") is True,
            raw=raw,
        )

    def channel_program(self, channel_id: str, day: str, retries: int = 2) -> list[Program]:
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                data = self.rpc(
                    "navigation",
                    "getChannelsProgram",
                    {"channelIds": [channel_id], "date": day},
                )
                rows = data.get(channel_id) or []
                programs = [program for row in rows if (program := self.parse_program(row))]
                return sorted(programs, key=lambda item: item.start)
            except NetiaApiError as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(0.5 * (attempt + 1))
        raise NetiaApiError(f"kanał {channel_id}, {day}: {last_error}")

    def epg(
        self,
        channels: list[Channel],
        days: list[str],
        *,
        workers: int = 8,
    ) -> tuple[dict[str, dict[str, list[Program]]], list[str]]:
        result: dict[str, dict[str, list[Program]]] = {day: {} for day in days}
        errors: list[str] = []
        jobs = [(day, channel) for day in days for channel in channels]

        with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
            futures = {
                executor.submit(self.channel_program, channel.id, day): (day, channel)
                for day, channel in jobs
            }
            for future in as_completed(futures):
                day, channel = futures[future]
                try:
                    result[day][channel.id] = future.result()
                except Exception as exc:
                    errors.append(f"{channel.title}: {exc}")
                    result[day][channel.id] = []
        return result, errors
