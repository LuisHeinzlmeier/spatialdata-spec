(storage-changelog)=
# Changelog

The changes in each version of the storage format, newest first. What each kind of version may
change, and what each version writes, is described in the {doc}`version history
<storage-format-versions>`. A pull request that changes the storage format adds a line under
*Unreleased*; a release gives that section its version and date.

## Unreleased

## 0.4.1 (2026-12-02)

- Labels: writers should not write boolean labels; the recommendation on how lower resolution levels
  are computed moves to the data model; the divergences from NGFF are documented
  ([#89](https://github.com/scverse/spatialdata-spec/pull/89)).
- Labels: writers should use the smallest integer type that holds all values; implementation note
  on the 2<sup>53</sup> limit and on negative values
  ([#101](https://github.com/scverse/spatialdata-spec/pull/101)).

## 0.4 (2026-10-29)

First release of this specification, together with storage formats 0.1–0.3: the formats that
`spatialdata` has written, described afterwards. What changed between them is in the
{ref}`compatibility-matrix` and the element versions of the version history.
