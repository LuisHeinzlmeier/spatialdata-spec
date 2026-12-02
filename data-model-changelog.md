(data-model-changelog)=
# Changelog

The changes in each version of the abstract data model, newest first. What each kind of version
may change is described in the {doc}`version history <data-model-versions>`. A pull request that
changes the data model adds a line under *Unreleased*; a release gives that section its version and
date.

## Unreleased

## 1.0.1 (2026-12-02)

- Labels: a nonzero value denotes the same instance at every resolution level; each pixel of a
  lower-resolution level should take the value of one of the full-resolution pixels it covers
  ([#95](https://github.com/scverse/spatialdata-spec/pull/95)).
- Labels: values should be non-negative and smaller than 2<sup>53</sup>
  ([#100](https://github.com/scverse/spatialdata-spec/pull/100)).

## 1.0 (2026-10-29)

First release of this specification: the data model as `spatialdata` has implemented it up to 0.8.
