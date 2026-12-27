"""Script for merging multiple PDFs together."""

import argparse
from collections.abc import Generator

from rich.progress import track
from rich.status import Status

from pdfnaut import PdfDocument
from pdfnaut.exceptions import PdfParseError


def get_range_from_string(value: str, page_count: int) -> Generator[int]:
    ranges = [val.strip() for val in value.split(",")]

    for rg in ranges:
        lower_rg = rg.lower()

        # word forms
        if lower_rg == "all":
            yield from range(page_count)
            continue
        if lower_rg == "odd":
            yield from range(0, page_count, 2)
            continue
        if lower_rg == "even":
            yield from range(1, page_count, 2)
            continue

        # single page
        try:
            page_num = int(rg)
        except ValueError:
            pass
        else:
            yield from range(page_num - 1, page_num)
            continue

        # page range in form FIRST-LAST
        first, sep, last = rg.partition("-")
        if not sep:
            raise ValueError(f"invalid range provided: {value!r}")

        try:
            start, end = int(first.strip()), int(last.strip())
        except ValueError as exc:
            raise ValueError(f"invalid range provided: {value!r}") from exc

        yield from range(start - 1, end)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="merge-pdf", description="merge multiple PDF documents together"
    )
    parser.add_argument("documents", nargs="+", type=str, help="the list of documents to merge")
    parser.add_argument(
        "-r", "--ranges", nargs="*", type=str, help="the page range to merge from each document"
    )
    parser.add_argument("-o", "--output", type=str, required=True, help="the final merged PDF")

    args = parser.parse_args()

    ranges = args.ranges if args.ranges else ["all" for _ in args.documents]

    if len(args.documents) != len(ranges):
        print("error: amount of documents and page ranges must match.")
        raise SystemExit(1)

    new_doc = PdfDocument.new()

    for nth, (doc_path, page_range) in enumerate(zip(args.documents, ranges), start=1):
        try:
            with PdfDocument(doc_path) as pdf:
                try:
                    page_nums = list(get_range_from_string(page_range, len(pdf.pages)))
                except ValueError as exc:
                    print(f"{exc}. skipping.")
                    continue

                for idx in track(page_nums, f"merging document {nth}/{len(args.documents)}"):
                    new_doc.pages.append(pdf.pages[idx])
        except FileNotFoundError:
            print(f"could not load PDF {doc_path!r} because it was not found. skipping.")
        except PdfParseError as exc:
            print(f"an error occurred while reading PDF {doc_path!r}: {exc}. skipping.")

    with Status(f"saving document to {args.output!r}", spinner="bouncingBar"):
        new_doc.save(args.output)

    print(f"successfully merged {len(args.documents)} document(s) into {args.output!r}.")
    new_doc.close()


if __name__ == "__main__":
    main()
