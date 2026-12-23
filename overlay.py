#!/usr/bin/env python3
"""Path of Exile 2 price overlay."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from poe2price.ninja import PriceClient
from poe2price.parser import parse_item_text
from poe2price.updater import check_and_install


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Show Path of Exile 2 item prices from poe.ninja."
    )
    parser.add_argument("--league", help="League id from poe.ninja. Defaults to the current league.")
    parser.add_argument(
        "--lookup",
        metavar="NAME",
        help="Look up one item name and print the poe.ninja result.",
    )
    parser.add_argument(
        "--item-file",
        metavar="PATH",
        help="Parse a copied item text file and print the price lookup.",
    )
    parser.add_argument(
        "--show-item",
        metavar="PATH",
        help="Open the overlay and display the price for a copied item text file.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print lookup results as JSON.",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Check GitHub for the newest stable release and install it.",
    )
    return parser


def result_payload(result) -> dict:
    payload = {
        "status": result.status,
        "message": result.message,
        "item": result.item_name,
        "league": result.league,
        "source": "poe.ninja",
    }
    if result.quote:
        quote = result.quote
        payload["price"] = {
            "name": quote.name,
            "baseType": quote.base_type,
            "category": quote.category,
            "variant": quote.variant,
            "primaryValue": quote.primary_value,
            "primaryCurrency": quote.primary_currency,
            "exaltedValue": quote.exalted_value,
            "chaosValue": quote.chaos_value,
            "listingCount": quote.listing_count,
            "cached": quote.cached,
            "stale": quote.stale,
            "display": quote.format_primary(),
        }
    return payload


def print_result(result, as_json: bool) -> int:
    payload = result_payload(result)
    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"item: {payload['item']}")
        print(f"league: {payload['league']}")
        print(f"status: {payload['status']}")
        print(f"message: {payload['message']}")
        if result.quote:
            quote = result.quote
            print(f"price: {quote.format_primary()}")
            if quote.exalted_value is not None:
                print(f"exalted: {quote.exalted_value}")
            if quote.chaos_value is not None:
                print(f"chaos: {quote.chaos_value}")
            print(f"category: {quote.category}")
            print(f"primaryValue: {quote.primary_value}")
            print(f"source: poe.ninja")
    return 0 if result.status == "priced" else 2


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.update:
        result = check_and_install()
        print(result.message)
        if result.status in {"up_to_date", "no_stable_release", "installed"}:
            return 0
        return 1
    client = PriceClient()

    if args.lookup or args.item_file:
        league = args.league or client.default_league()
        if args.item_file:
            text = Path(args.item_file).read_text(encoding="utf-8")
            item = parse_item_text(text)
            if item is None:
                print("That file is not Path of Exile item text.", file=sys.stderr)
                return 1
            result = client.lookup(item, league=league)
        else:
            result = client.lookup_name(args.lookup, league=league)
        return print_result(result, args.json)

    from poe2price.app import OverlayApp

    app = OverlayApp(client=client, league=args.league)
    if args.show_item:
        text = Path(args.show_item).read_text(encoding="utf-8")

        def show(attempt: int = 0) -> None:
            if app.league or attempt >= 40:
                app.lookup_text(text)
                return
            app.root.after(250, lambda: show(attempt + 1))

        app.root.after(400, show)
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
