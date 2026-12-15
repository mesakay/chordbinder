"""Stress test of the web app's search: many filter combinations against the
live MusicBrainz / ListenBrainz, reporting results, relaxed filters, time and
errors. Run from the project folder:

    python tools/stress_search.py            # ~40 combinations, about 10 minutes
    python tools/stress_search.py --quick    # 12 combinations

Prints one line per combination and a summary; exit code 1 if any search
failed or came back empty.
"""
from __future__ import annotations

import argparse
import sys
import time

from chordbinder.search.discover import Discoverer, ListenBrainz
from chordbinder.sources.base import HttpClient
from chordbinder.sources.cache import DiskCache
from chordbinder.sources.musicbrainz import MusicBrainz

COMBOS = [
    # single filters
    {"decade": 1970}, {"genre": "folklore"}, {"genre": "tango"}, {"country": "AR"}, {"country": "BR"},
    {"genre": "rock"}, {"decade": 1920},
    # the ones maria tried
    {"country": "AR", "decade": 1970}, {"country": "AR", "genre": "folklore", "decade": 1990},
    {"country": "AR", "genre": "rock en español", "decade": 1980},
    # country x genre x decade
    {"country": "UY", "genre": "folklore"}, {"country": "CL", "genre": "rock", "decade": 1990},
    {"country": "MX", "genre": "ranchera", "decade": 1960}, {"country": "ES", "genre": "flamenco"},
    {"country": "CO", "genre": "cumbia", "decade": 1980}, {"country": "CU", "genre": "trova", "decade": 1970},
    {"country": "PE", "decade": 2000}, {"country": "US", "genre": "blues", "decade": 1950},
    {"country": "GB", "genre": "rock", "decade": 1960}, {"country": "BR", "genre": "bossa nova", "decade": 1960},
    {"country": "IE", "genre": "folk"}, {"country": "FR", "genre": "chanson", "decade": 1960},
    {"country": "IT", "genre": "cantautori", "decade": 1970}, {"country": "DE", "genre": "schlager"},
    {"country": "PT", "genre": "fado"}, {"country": "JM", "genre": "reggae", "decade": 1970},
    {"country": "AR", "genre": "tango", "decade": 1940}, {"country": "AR", "genre": "cuarteto"},
    {"country": "AR", "genre": "pop", "decade": 2010}, {"country": "AR", "genre": "metal"},
    # odd ones: should relax, never fail
    {"country": "IS", "genre": "cumbia", "decade": 1930}, {"genre": "vaporwave"}, {"country": "NZ", "decade": 2020},
    # text + filters
    {"text": "zamba", "country": "AR"}, {"title": "reloj"}, {"title": "creep"}, {"artist": "Soda Stereo"},
    {"text": "amor", "decade": 1980, "country": "MX"},
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--no-cache", action="store_true", help="ask MusicBrainz every time (slow)")
    args = ap.parse_args()
    combos = COMBOS[:12] if args.quick else COMBOS
    mb = MusicBrainz(HttpClient(min_interval=1.1, cache=None if args.no_cache else DiskCache()))
    d = Discoverer(mb, ListenBrainz(mb.http))
    bad = 0
    t_all = time.monotonic()
    for c in combos:
        t0 = time.monotonic()
        label = " ".join(f"{k}={v}" for k, v in c.items())
        try:
            r = d.discover(**c)
            first = r.items[0].artist if r.items else "-"
            variety = len({c.artist for c in r.items[:20]})
            ok = r.total > 0
            bad += not ok
            print(f"{'OK ' if ok else 'EMPTY'} {label:<45} total={r.total:<4} relaxed={','.join(r.relaxed) or '-':<14}"
                  f" first={first[:28]:<28} artists(top20)={variety:<3} {time.monotonic() - t0:5.1f}s", flush=True)
        except Exception as e:  # noqa: BLE001 - report every failure and go on
            bad += 1
            print(f"FAIL  {label:<45} {e.__class__.__name__}: {e}  {time.monotonic() - t0:5.1f}s", flush=True)
    print(f"\n{len(combos) - bad}/{len(combos)} combinations with results, {time.monotonic() - t_all:.0f}s in total")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
