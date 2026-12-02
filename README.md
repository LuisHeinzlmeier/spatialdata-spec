# SpatialData specifications: storage format 0.4

This branch holds the storage format of the [SpatialData](https://github.com/scverse/spatialdata)
specification, version 0.4: how a dataset is stored (Zarr, Parquet, built on OME-NGFF). It encodes
version 1.0 of the abstract data model (container format 0.2), which is on the branch
`data-model`: each part of the storage format follows the part of the data model it encodes,
included from there when the website (branch `site`) builds the pages.

- [`storage-format.md`](storage-format.md): the storage format
- [`storage-format-conformance.md`](storage-format-conformance.md): example stores and validation
- [`storage-format-versions.md`](storage-format-versions.md): all storage format versions
- [`storage-format-changelog.md`](storage-format-changelog.md): the changes in each version

Every storage format version is a tag `storage-format-<version>`, the text as first released. This
branch holds the development version: the changes merged since the last release, each listed under
*Unreleased* in the changelog. How to contribute is in
[`.github/CONTRIBUTING.md`](.github/CONTRIBUTING.md). Pushing a tag creates the GitHub release of
that version, with its section of the changelog as notes (`.github/workflows/release.yaml`).

The specification text is licensed under CC-BY-4.0 ([LICENSE.md](LICENSE.md)).
