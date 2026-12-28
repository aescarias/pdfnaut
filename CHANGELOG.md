<!-- markdownlint-configure-file { "MD024": { "siblings_only": true } } -->
# Changelog

This is the changelog for pdfnaut. Versions follow the scheme specified in the [Contributing Guide](./CONTRIBUTING.md#versioning). Dates are specified in YYYY-MM-DD format.

## [unreleased]

### Additions

- Page-tree inheritance for `CropBox`, `MediaBox`, `Resources`, and `Rotate`.
- Named actions (`NamedAction`).
- Observer-based dirty tracking system for mutable COS containers.
- `CoordSystem` and `CoordinateTransformer` to support PDF- and image-space coordinates for pages, annotations, and destinations; PDF space remains the default.
- `ascii_strings` option in `PdfSerializer`.

### Changes

- Support assigning annotation lists in `Page.annotations`.
- `Page.annotations` no longer returns `None` for pages without annotations, but rather an empty sequence.
- Support assigning `OutlineTree` (or `None`) via `pdf.outlines = ...`
- Make `OutlineTree` constructor arguments optional so standalone trees can be created directly.
- Allow adding and managing children on unattached `OutlineItem` and `OutlineTree` instances, flushing and relinking both buffered and existing child subtrees recursively when attached to a document.
- Keep `OutlineTree` catalog attachment lazy until outline items are mutated, guarding absent or null `/Count` and `/Outlines` entries without mutating read-only or unmodified documents.
- Mutable COS containers (`PdfDictionary`, `PdfArray`, and `PdfStream`) are no longer hashable.
- Treat null entries as missing in `PdfDictionary`.
- PDF objects no longer inherit from `PdfDictionary`. Accessing the underlying dictionary can be done via the `_raw` attribute.
- Make `PdfReference` and `PdfOperator` immutable objects. `PdfReference.with_resolver` returns a new object rather than mutating in-place.
- Make `PdfReference` iterable, allowing `tuple(ref)` and `obj_num, gen_num = ref`.
- `PageList` and `OutlineList` now use a version counter for cache invalidation rather than hashing.
- Cache `OutlineList` via an explicit `None` check on `OutlineItem.children` and `OutlineTree.children` rather than sequence truthiness.
- Split `PdfModel` equality semantics into `ValueModel` (dictionary value equality) and `IndirectModel` (document/indirect-object identity equality).
- Replace `params` dict in `serialize` with explicit `eol` and keyword-only `keep_ascii` arguments, requiring `eol` when serializing `PdfStream` objects.
- Refactor `PdfSerializer.generate_xref_section` to group contiguous object numbers in a single pass and raise `PdfWriteError` on duplicate object numbers.
- Standardize ASCII encoding for PDF syntax in `PdfSerializer`.
- Reject negative `startxref` in `PdfSerializer.write_trailer`.
- Accept any `Sequence[float]` when setting page boxes.
- Normalize `Page.rotation` values on read/write.
- Use string enum instead of string literals in `Page.tab_order`.
- Initialize an empty `/Resources` dictionary when constructing a new `Page`.
- Remove `pdf` and `indirect_ref` from `Page.__init__`.
- Require keyword arguments for optional `Page.from_dict` parameters.
- Ignore null-like entries in `Contents` arrays.
- Enforce keyword-only arguments for optional parameters in annotation constructors.
- Make `flags` and `color` arguments in `OutlineItem` keyword-only.
- Allow `action_or_dest` to be optional (`None`) on `OutlineItem` for grouping items, alongside replacing `action` and `destination` in `LinkAnnotation` and `OutlineItem` with `action_or_dest`.
- Expand init parameters in annotation subclasses with annotation-specific attributes.

### Fixes

- Return `EllipseAnnotation` in `AnnotationList`.
- Guard `flatten_outlines` against cycles in sibling chains, with an optional `raise_on_cycle` flag.
- Clamp out-of-bounds negative indices to `0` in `OutlineList._norm_idx_of`.
- Fix `OutlineList` sibling and parent pointer updates on `append`, `insert`, and `pop` across single-item, head, tail, and middle positions.
- Clear conflicting `/Dest` or `/A` keys when assigning `destination` or `action` in `OutlineItem`.
- Recalculate visible item counts recursively across outline subtrees and `OutlineTree.open`/`close`, and guard `OutlineItem.open`/`close` when no children exist.
- Raise `TypeError` instead of using `assert` for non-`OutlineItem` values in `OutlineList.__setitem__`.
- Tighten `is_outline_tree` detection using `/Type /Outlines` and item-only dictionary keys.
- Zero-pad two-digit hex escapes and escape PDF delimiters when serializing PDF names (`PdfName`).
- Reject non-finite numbers and booleans when serializing PDF numeric objects via `serialize_numeric`.
- Format floats in fixed-point notation when writing PDF real numbers; previous behavior serialized `0.00001` as `1e-5` which is invalid.
- Return empty list from `generate_xref_section` when given no rows; previous behavior would raise `IndexError`.
- Handle empty cross-reference tables during compressed XRef serialization by defaulting to empty content and `[1, 1, 1]` byte widths.
- Properly derive object number to store compressed XRef stream on serialization by computing the highest object number across non-empty subsections; previous behavior could compute the wrong object number and potentially obscure an existing object.
- Preserve XRef stream dictionary fields after merging trailer entries during compressed XRef serialization; previous behavior allowed the trailer to overwrite the computed entries.

### Removals

- `Page.new_annotations()`. Use `page.annotations = []` instead.
- `PdfDocument.new_outline()`. Use `pdf.outline = OutlineTree()` instead.

## [0.14.1] (2026-12-12)

### Fixes

- Ellipse annotations now receive the correct annotation subtype.
- `border_effect` property in `EllipseAnnotation` and `RectangleAnnotation` now usable.
- Fix incorrect type hint of `LineAnnotation` `p1` and `p2` attributes.

## [0.14.0] (2026-12-11)

### Additions

- Python 3.15 support.
- `PdfDocument` is now usable as a context manager.
- New lexer/parser model in replacement of `PdfTokenizer`: `PdfLexer` and `PdfObjectParser`. This separates lexical analysis from PDF object parsing.
- New reader/writer model in replacement of `PdfParser`: `PdfReader` and `PdfWriter`. This separates PDF document reading from PDF writing.
- New content stream parser `ContentStreamParser` in replacement of `ContentStreamTokenizer`. The new parser emits inline images separately from PDF content stream operators.
- Pass-through read/write of image stream filters `DCTDecode` (JPEG), `JPXDecode` (JPEG 2000), `CCITTFaxDecode`, and `JBIG2Decode`.
- Stream encoding using predictor 15 (PNG optimum).
- Ellipse annotations (`EllipseAnnotation`) and border effects (`AnnotationBorderEffect`).
- Keyword-only argument support in dictmodels.
- Class variable support in dictmodels.
- Self-referential type hint support in dictmodels.

### Changes

- The `PdfDocument` constructor now accepts buffer objects (`bytes`, `bytearray`, and `memoryview`), as well as filenames and file-like objects.
- Name objects and hex strings are now immutable.
- `DeveloperExtension.url` is now required (per PDF spec errata).
- `Action.next_action` is now keyword-only.
- Make the `ViewerPreferences` and `MarkInfo` constructors keyword-only
- No longer parse PDF header on every incremental update parse.
- Emit warning on encountering an unknown security handler.
- Emit warning on missing EOD marker in `ASCIIHexFilter.decode()` and `RunLengthFilter.decode()`.
- Ignore data after first EOD marker found in `ASCIIHexFilter.decode()`.
- Raise `PdfFilterError` when finding an invalid character in `ASCIIHexFilter.decode()`, instead of propagating `binascii.error` as it did previously.
- Use byte arrays in `RunLengthFilter`.
- Reject directly adjacent numbers with sign prefixes.
- Reject invalid escape sequences in name objects.
- Reject duplicate or invalid keys in dictionaries.
- Reject invalid object identifiers such as `-1 0 R`.
- Raise `ValueError` instead of `NotImplementedError` on encountering unsupported union types or Annotated forms in dictmodel field definitions.

### Removals

- `PdfDocument.from_filename`. Filenames are now allowed in the `PdfDocument` constructor, so a separate class method is no longer needed.
- `PdfTokenizer`. This tokenizer has been replaced by `PdfLexer` and `PdfObjectParser`.
- `ContentStreamTokenizer`. This tokenizer has been replaced by `ContentStreamParser`.
- `cos.helpers` module. Removed due to circular import issues. Its functions were moved to other modules: `deref`, `into_bytes`, and `is_null_like` were moved to the `cos.objects.base` module; `ensure` is now an internal function.
- `PdfName` can no longer be generic.
- `PdfComment`. This is a legacy from the old `PdfParser`, which emitted comments as their own special objects. Comments are now only emitted as tokens at the lexer level and do not need a special object.

### Fixes

- Fix wrong type hint of the `ids` parameter of `StandardSecurityHandler`.
- Fix `LineAnnotation.line_ending_color` and `RectangleAnnotation.interior_color` not being usable due to missing field encoder/decoder.
- Do not allow embedded comments in hex strings. While whitespace is permitted by the spec, comments are not.
- Use output of previous filter when decoding streams with multiple filters.
- Use original unfiltered row instead of already filtered row during PNG predictor encoding.
- Normalize newlines in literal strings to `\n`.
- Append pad digit when reading odd-length byte sequences in `ASCIIHexFilter.decode()`.
- Honor `init` and `repr` arguments when provided to the `dictmodel` decorator.

## [0.13.0] (2026-08-07)

### Additions

- PDF page labels via `PdfDocument.page_labels`.
- `LineAnnotation` and `RectangleAnnotation`.
- `PdfDocument.open_action`.
- Name trees and number trees.
- `PdfTokenizer.match` for matching delimiters/tokens explicitly.
- `PdfTokenizer.skip_ws_comment` for skipping PDF whitespace and comments.

### Changes

- Replace uses of byte string concatenation with byte arrays.
- Explicitly check for start and end tokens in `parse_*` methods of `PdfTokenizer` and `PdfParser`.
- Error on encountering unclosed arrays and strings.
- Replace `LinkHighlightMode` literal with enum.
- Replace `BorderStyle` literal with `BorderStyleType` enum.
- Use `BorderStyleType` enum for `AnnotationBorderStyle.style`
- Add `__str__` method to `AnnotationReplyType` enum.
- Make `Annotation.contents` and `Annotation.name` optional as per the PDF spec.
- Change field type of the following fields to use the Python `list` type instead of `PdfArray`:
  - `Annotation.rect` and `Annotation.color`
  - `AnnotationBorderStyle.dash_pattern`
  - `LinkAnnotation.quad_points`
  - `ViewerPreferences.print_page_range`
  - `OutlineItem.color`
  - `Page.mediabox`, `Page.cropbox`, `Page.bleedbox`, `Page.trimbox`, and `Page.artbox`
- Account for `default` and `default_factory` in accessors by converting `Field.default` into a property. `default_value` is the name of the new parameter for specifying immutable defaults.
- Use mapping for default values in dictmodel init instead of relying on `repr()`.
- Rename and/or move `utils` functions:
  - `is_null()` is now `cos.helpers.is_null_like()`.
  - `ensure_object()` is now `cos.helpers.deref()`.
  - `ensure_bytes()` is now `cos.helpers.into_bytes()`.
  - `clone_into_document` and `copy_object` now part of `common.copying`; `is_page_or_page_tree` now private.
  - `generate_file_id()` now part of `cos.parser`.
  - `get_closest` and `batched` moved into private `_utils` module.
- Include `PdfStream` in `PdfObject` union type.

### Fixes

- Set proper type and enum values to `AnnotationReplyType`.
- Guarantee that `Annotation` appended to annotation list is correctly mapped to the PDF object store.
- Fix value of `OutlineItem.color` not being set properly when unspecified.
- Fix `Destination.page` causing `NameError` due to `Page` usage.
- Properly check if PDF header comment appears at the start of file.
- Clear `Metadata` key before attempting to remove object reference.

## [0.12.0] (2026-05-05)

### Additions

- Add `PdfDocument.copy_metadata` for reconciling PDF metadata sources.
- Add `Page.new_annotations` for initializing the annotation list.
- Add `Annotation.border_style` attribute and the related `AnnotationBorderStyle` class.
- Add `URIAction`, `MarkupAnnotation`, `LinkAnnotation`, and `TextAnnotation`
- Add support for dictmodel and transform (custom encoder/decoder) accessors.
- Add support for `__post_init__` in dictmodels and `default_factory` in dictmodel fields.
- Split `lookup_accessor` into `lookup_accessor_by_type` and `lookup_accessor_by_field`.

### Changes

- Allow deleting XMP properties by setting them to `None`.
- Move destination-related objects from `actions` to `destinations` module.
- Return specialized annotation types in `AnnotationList` when available (falling back to the base `Annotation` class).
- Use /Length key in inline images when available.
- Standardize PDF spec references in documentation.
- Auto convert PDF object types when accessed via dictmodels.

### Fixes

- Always assign PDF document instance to pages that interact with `PageList`.
- Fix handling of `T | None` union syntax in dictmodels.
- Fix Python 3.10 specific bug that caused CryptProvider subclasses to fail with `TypeError: <class> takes no arguments`. This is due to CryptProvider being a protocol and protocols not properly generating their `__init__` method.
- Ensure that `XmpMetadata` always writes deletions to the underlying XMP packet.
- Move XML property cache to `XmpMetadata`. Previously, each descriptor handled its own cache, which caused data leaking between XMP instances.
- Improve handling of explicit nulls in PDF dictionaries.
- Validate hex strings during parsing.

## [0.11.1] (2026-03-08)

### Fixes

- Fix `Action` creation failure due to wrong dictionary key.
- Account for `Destination` objects when setting destinations in `GoToAction` and `OutlineItem`.
- Update type hint in `OutlineItem` to account for named destinations.
- Update and add docs to `Destination`.

## [0.11.0] (2026-03-07)

### Additions

- Allow modifying annotations in pages by adding `AnnotationList` for `Page.annotations`.
- Read/write support for document outlines via `PdfDocument.outline`.
- Add `Destination` and `GoToAction`.

### Changes

- Rewrite `PdfSerializer` to use BytesIO rather than a list of bytes (accessed via the `content` attribute), considerably reducing the amount of time taken to write a document.
- Move annotations to separate `pdfnaut.objects.annotations` module.
- Move to 3.10 union syntax in dictmodels (`T | None`).
- Allow the `@dictmodel` decorator to be used without parentheses.

### Removals

- Drop support for Python 3.9.
- `BitFlagAccessor` removed as it was causing type errors in Python 3.13 and later and was also unused.
- `PdfSerializer.objects` attribute removed as it was not directly used by the class. Users are now expected to create the mapping of objects themselves.

### Fixes

- Set proper `stop` default to `PageList.index` method.

## [0.10.0] (2025-08-05)

### Additions

- Mark information dictionary via `MarkInfo` and `PdfDocument.mark_info`
- Developer extensions dictionary via `ExtensionMap` and `PdfDocument.extensions`.
- Viewer preferences via `ViewerPreferences` and `PdfDocument.viewer_preferences`.
- Write support for the `PdfDocument` properties `language`, `page_mode`, and `page_layout`.

### Changes

- Rename enum members from `TitleCase` to `UPPER_SNAKE_CASE` to conform with Python naming conventions for constants.
- Warn for issues in non-conforming documents.
- Improve performance when parsing indirect references by no longer using regex.
- Replace field-accessor system with dictmodels. See the dev guide for details.
- `PdfDocument.from_filename` now accepts `pathlib.Path` objects.
- Improve page cloning mechanism so more complex pages can be copied without causing recursion errors.

### Fixes

- Parentheses in literal strings are now always escaped. The balancing behavior implemented previously was incorrect.
- Address float imprecision in `parse_iso8601` date utility.

## [0.9.0] (2025-07-06)

### Additions

- `PdfDocument.pages` for inserting, removing, and replacing pages.
- Support writing to objects inside object streams.
- Inline image parsing for content streams via `PdfInlineImage`.
- `flatten_pages` is now part of the public API.
- Add `skip_if_comment` and `parse_kv_map_until` to tokenizer.

### Changes

- Hashing and comparison support for PDF objects.
- Rename `ContentStreamIterator` to `ContentStreamTokenizer`.

### Fixes

- No longer parse indirect references in content streams as they are not allowed in this context and they cause problems with expression such as `1 0 0 RG`.
- Tolerate real numbers that start and end with a trailing or leading period (`.25`, `10.`).
- Skip comments when parsing container types such as arrays.
- No longer skip character after parsing tokens in content streams. This caused problems with expression such as `[1 0 0]TJ`

## [0.8.0] (2025-03-08)

### Additions

- Read/write support for document permissions via `UserAccessPermissions` and `PdfDocument.access_permissions`.
- Read/write support for XMP metadata.
- Support for saving documents to in-memory byte objects.
- Create PDF documents using `PdfDocument.new`.
- Modify streams in-place using `PdfStream.modify`.
- Support for Python 3.13.
- Add remaining page boundaries to `Page`: BleedBox, TrimBox, and ArtBox.
- Add `Annotation.color` field.

### Changes

- Cache objects within object streams.
- Allow date utilities to encode date strings in partial form.
- Gracefully handle circular references.
- Write file identifier entry in trailer when saving documents.
- Move utilities to `pdfnaut.common` package.
- Rename `PdfDocument.info` to `PdfDocument.doc_info`.
- Rename `PdfDocument.metadata` to `PdfDocument.xmp_info`.
- Raise `CryptProviderMissingError` rather than `NotImplementedError` when attempting to decrypt documents without a crypt provider.

### Removals

- `PdfDate` in favor of separate date utility functions.

### Fixes

- Acknowledge Crypt filter params in `PdfStream.create`.
- Process contiguous octal escape sequences properly. Also guarantee that octal escape codes are always encoded as a single byte.
- Populate free list with correct values when writing a document.
- Use correct bit positions in `AnnotationFlags`.

## [0.7.0] (2024-11-30)

### Additions

- Support for writing PDF documents.
- Support for adding, freeing, and removing PDF objects via `PdfParser.objects`.
- Support for reading hybrid-reference files.
- Support for `pyca/cryptography` alongside `pycryptodome`.
- Encoding support for PDF streams via `PdfStream.create`.
- Encoding support for RunLengthEncode filter.

### Changes

- Tolerate documents that do not immediately start with the PDF header.
- Set `PdfDocument` to inherit from `PdfParser`.
- Rewrite PDF classes to use descriptor-based field system.
- Replace `PdfParser.updates` items with `PdfXRefSection` instances.

### Removals

- `PdfXRefTable` removed in favor of `PDFXRefSection` class.

### Fixes

- Add values for `length` and `byteorder` arguments for an `int.to_bytes` call occurring in the FlateDecode filter.

## [0.6.0] (2024-09-21)

### Additions

- Automatic indirect reference resolution with `PdfDictionary` and `PdfArray` replacing the built-in `list` and `dict` types.
- Partial implementation of the `Page`, `Info`, and `Annotation` classes.
- Read/write support for PDF dates and text strings.
- Read/write support for PDFDocEncoded strings.
- Caching for PDF indirect objects.

### Removals

- Drop support for Python 3.8.
- `typings` package removed in favor of more flexible class-based implementations.

### Fixes

- Do not skip character when processing literal strings with octal escape sequences (`\ddd`).
- Add default `byteorder` value to instances of `int.from_bytes` and `int.to_bytes` in code. This argument was not specified by default in Python 3.10 and earlier.
- Move `TypeAlias` import to type checking clause. `TypeAlias` was added in 3.10 and hence importing modules that depend on it would cause problems on 3.9.
- Replace typing's `Protocol` with the typing-extensions version. In some 3.9 releases, inheriting from Protocol subclasses can cause problems.

## [0.5.0] (2024-08-08)

### Additions

- `ContentStreamIterator` for iterating over PDF content streams.
- Add convenience functions to tokenizer such as `peek()`, `skip()`, `consume()`, `matches()`, `skip_while()` and `consume_while()`.
- Replace `current_to_eol()` and `next_eol()` in tokenizer with `peek_line()` and `skip_next_eol`.

### Changes

- Rename `PdfIndirectRef` to `PdfReference`.
- Rename `PdfParser.version` to `PdfParser.header_version` to reflect the version source.
- Move `pdfnaut.objects` package to `pdfnaut.cos.objects`.

## [0.4.0] (2024-07-15)

### Additions

- `PdfDocument.access_level` for retrieving document permission/encryption status.
- Read and write support for PDF 1.5 cross-reference streams.

### Changes

- Depend on `typing-extensions` for all supported Python versions.
- Rename `PdfParser.resolve_reference` to `PdfParser.get_object` for parity with other PDF libraries.
- Rename `PdfTokenizer.is_content_stream` to `PdfTokenizer.parse_operators`.
- Rename `PdfSerializer.generate_standard_xref_table` to `PdfSerializer.generate_xref_table`.
- Rename `PdfStream.decompress` to `PdfStream.decode`.
- Move `PdfTokenizer`, `PdfParser`, and `PdfSerializer` to `pdfnaut.cos` package.
- Move Standard security handler to `pdfnaut.security` module.

## [0.3.1] (2024-06-08)

### Fixes

- Allow writing XRef tables with multiple subsections.

## [0.3.0] (2024-05-26)

### Additions

- `TypedDicts` for representing PDF dictionaries including the trailer, catlaog, outlines, and others. This introduces the `typing-extensions` dependency for users running Python 3.11 or earlier.
- The `PdfDocument` class as a foundation for the high-level document API.
- Allow specifying `strict` mode when processing non-spec-compliant PDF documents.

### Changes

- Improve performance when tokenizing indirect references by first checking for a digit before invoking regex.
- Tolerate standard XRef entry lines that are not 20 bytes long.
- Tolerate incorrect `startxref` offsets when reading documents.

## [0.2.0] (2024-05-05)

### Additions

- Encoding support for ASCIIHexDecode, ASCII85Decode, and FlateDecode filters.
- Decoding support for RunLengthDecode filter.
- Framework for encrypting objects via the Standard security handler.

### Fixes

- Do not attempt to decrypt `Encrypt` trailer in dictionary.
- Apply PNG prediction functions at byte level rather than sample level in FlateDecode, meaning that all color components of a sample are processed.
- Remove broken TIFF predictor.

## [0.1.1] (2024-04-14)

### Additions

- Publish documentation to Read the Docs
- Rename `PdfParser.update_xrefs` to `PdfParser.updates`.

### Fixes

- Properly handle whitespace characters occurring at the end of data when processing tokens that may contain them such as indirect references.

## [0.1.0] (2024-03-30)

The first release of pdfnaut. :tada:

[unreleased]: https://github.com/aescarias/pdfnaut/compare/v0.14.1...HEAD
[0.14.1]: https://github.com/aescarias/pdfnaut/compare/v0.14...v0.14.1
[0.14.0]: https://github.com/aescarias/pdfnaut/compare/v0.13...v0.14
[0.13.0]: https://github.com/aescarias/pdfnaut/compare/v0.12...v0.13
[0.12.0]: https://github.com/aescarias/pdfnaut/compare/v0.11.1...v0.12
[0.11.1]: https://github.com/aescarias/pdfnaut/compare/v0.11...v0.11.1
[0.11.0]: https://github.com/aescarias/pdfnaut/compare/v0.10...v0.11
[0.10.0]: https://github.com/aescarias/pdfnaut/compare/v0.9...v0.10
[0.9.0]: https://github.com/aescarias/pdfnaut/compare/v0.8...v0.9
[0.8.0]: https://github.com/aescarias/pdfnaut/compare/v0.7...v0.8
[0.7.0]: https://github.com/aescarias/pdfnaut/compare/v0.6...v0.7
[0.6.0]: https://github.com/aescarias/pdfnaut/compare/v0.5...v0.6
[0.5.0]: https://github.com/aescarias/pdfnaut/compare/v0.4...v0.5
[0.4.0]: https://github.com/aescarias/pdfnaut/compare/v0.3.1...v0.4
[0.3.1]: https://github.com/aescarias/pdfnaut/compare/v0.3...v0.3.1
[0.3.0]: https://github.com/aescarias/pdfnaut/compare/v0.2...v0.3
[0.2.0]: https://github.com/aescarias/pdfnaut/compare/v0.1.1...v0.2
[0.1.1]: https://github.com/aescarias/pdfnaut/compare/v0.1...v0.1.1
[0.1.0]: https://github.com/aescarias/pdfnaut/releases/tag/v0.1
