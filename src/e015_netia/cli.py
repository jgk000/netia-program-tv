from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

from .netia import (
    PACKAGE_LABELS,
    WARSAW,
    NetiaApiError,
    NetiaClient,
    load_channel_snapshot,
    merge_channels,
    save_channel_snapshot,
)
from .render import render_html


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generuje statyczną stronę HTML z programem TV Netia GO dla pakietu L."
    )
    parser.add_argument(
        "-o",
        "--output",
        default="program_tv.html",
        help="ścieżka wyjściowego pliku HTML (domyślnie: program_tv.html)",
    )
    parser.add_argument(
        "--zakres",
        choices=("pelny", "katalog"),
        default="pelny",
        help=(
            "pelny = kanały dziedziczone z XS/S/M/L; "
            "katalog = wyłącznie pozycje widoczne w katalogu L Netia GO"
        ),
    )
    parser.add_argument(
        "--data",
        metavar="RRRR-MM-DD",
        help="pierwszy dzień ramówki; domyślnie dzisiaj według strefy Europe/Warsaw",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="liczba równoległych pobrań EPG (domyślnie: 8)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="limit czasu pojedynczego żądania HTTP w sekundach (domyślnie: 30)",
    )
    parser.add_argument(
        "--kanaly",
        default="channels.json",
        help="migawka listy kanałów używana, gdy API zwróci niepełną listę (domyślnie: channels.json)",
    )
    parser.add_argument(
        "--min-kanalow",
        type=int,
        default=50,
        help="minimalna liczba kanałów; poniżej generator kończy się błędem (domyślnie: 50)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not 1 <= args.workers <= 16:
        print("--workers musi mieć wartość od 1 do 16", file=sys.stderr)
        return 2

    if args.data:
        try:
            first_day = datetime.strptime(args.data, "%Y-%m-%d").date()
        except ValueError:
            print("--data musi mieć format RRRR-MM-DD", file=sys.stderr)
            return 2
    else:
        first_day = datetime.now(WARSAW).date()
    days = [first_day, first_day + timedelta(days=1)]
    days.extend(first_day - timedelta(days=offset) for offset in range(1, 8))
    day_keys = [day.isoformat() for day in days]

    client = NetiaClient(timeout=args.timeout)
    try:
        print("Łączę z publicznym API Netia GO…")
        client.connect()
        print("Pobieram informacje o pakiecie L…")
        package_info = client.package_info("cp_l")
        print(f"Pobieram listę kanałów ({PACKAGE_LABELS[args.zakres]})…")
        live_scopes = client.channels_by_scope()
        snapshot_path = Path(args.kanaly)
        snapshot = load_channel_snapshot(snapshot_path)
        live = live_scopes[args.zakres]
        cached = snapshot.get(args.zakres) or []
        if len(live) >= max(args.min_kanalow, int(len(cached) * 0.8)):
            channels = live
            if save_channel_snapshot(snapshot_path, live_scopes):
                print(f"Zaktualizowano migawkę listy kanałów: {snapshot_path}")
        else:
            channels = merge_channels(cached, live)
            print(
                f"Uwaga: API zwróciło tylko {len(live)} kanałów; "
                f"używam migawki {snapshot_path} ({len(channels)} kanałów)."
            )
        if len(channels) < args.min_kanalow:
            raise NetiaApiError(
                f"za mało kanałów ({len(channels)} < {args.min_kanalow}); "
                f"uruchom generator lokalnie, aby odświeżyć {snapshot_path}"
            )

        request_count = len(channels) * len(days)
        print(
            f"Pobieram ramówkę dla {len(channels)} kanałów i {len(days)} dni "
            f"({request_count} żądań)…"
        )
        epg, errors = client.epg(channels, day_keys, workers=args.workers)

        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        html = render_html(
            package_info=package_info,
            channels=channels,
            epg=epg,
            days=days,
            scope_label=PACKAGE_LABELS[args.zakres],
            errors=errors,
            generated_at=datetime.now(WARSAW),
        )
        output.write_text(html, encoding="utf-8")
    except NetiaApiError as exc:
        print(f"Błąd: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Błąd zapisu/odczytu pliku: {exc}", file=sys.stderr)
        return 1

    print(f"Gotowe: {output.resolve()}")
    print(f"Kanały: {len(channels)}; błędne fragmenty EPG: {len(errors)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
