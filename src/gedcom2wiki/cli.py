"""The gedcom2wiki command."""

import argparse
import logging
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from gedcom2wiki.gedcom.model import FamilyTree
from gedcom2wiki.gedcom.parser import GedcomError, parse
from gedcom2wiki.photos import download_photos
from gedcom2wiki.site.builder import ASSETS, Biographer, build_site

DEFAULT_MODEL = "llama3.1:8b"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gedcom2wiki",
        description="Turn a GEDCOM file into a browsable family tree website.",
    )
    parser.add_argument("gedcom", type=Path, help="the GEDCOM (.ged) file to read")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("out"),
        help="folder to write the website to (default: %(default)s)",
    )
    parser.add_argument(
        "--no-validate",
        dest="validate",
        action="store_false",
        help="leave out the data validation report",
    )
    parser.add_argument(
        "--no-photos",
        dest="photos",
        action="store_false",
        help="do not download the photos the file links to",
    )
    parser.add_argument(
        "--llm",
        action="store_true",
        help="write a biography for everyone with a local Ollama model (slow)",
    )
    parser.add_argument(
        "--llm-model",
        metavar="NAME",
        default=DEFAULT_MODEL,
        help="the Ollama model to use with --llm (default: %(default)s)",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="print more about each step"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    logging.basicConfig(format="%(levelname)s: %(message)s")
    logging.getLogger("gedcom2wiki").setLevel(
        logging.DEBUG if args.verbose else logging.WARNING
    )
    start = time.perf_counter()

    try:
        tree = parse(args.gedcom)
    except (OSError, GedcomError) as error:
        sys.exit(f"Could not read {args.gedcom}: {error}")

    biographer = _biographer(tree, args.llm_model) if args.llm else None
    photos = download_photos(tree, args.output / ASSETS) if args.photos else {}
    index = build_site(
        tree,
        args.output,
        photos=photos,
        biographer=biographer,
        include_report=args.validate,
    )

    print(
        f"Built {len(tree.persons):,} people and {len(tree.families):,} families "
        f"in {time.perf_counter() - start:.1f} seconds"
    )
    print(f"Open the wiki at: {index.resolve().as_uri()}")


def _biographer(tree: FamilyTree, model: str) -> Biographer:
    try:
        from gedcom2wiki import biography  # needs the optional ollama package
    except ModuleNotFoundError:
        sys.exit("--llm needs the llm extra; install it with: uv sync --extra llm")
    try:
        biography.prepare(model)
    except biography.BiographyError as error:
        sys.exit(f"{error}\nIs Ollama running? See https://ollama.com")
    return lambda person: biography.generate_bio(person, tree, model)
