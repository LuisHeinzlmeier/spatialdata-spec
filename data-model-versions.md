(data-model-versions)=
# Data model version history

The abstract data model is versioned as `MAJOR.MINOR.PATCH`. A patch version collects corrections
and added or changed recommendations, so the same datasets are valid; a minor version adds concepts
that older readers can safely ignore; a major version removes or changes a concept. Each
{ref}`storage format version <storage-versions>` encodes one data model version (without its patch
number: the two parts have their own patch releases), which is
therefore not written to stores. Corrections can also be made to a released version without a new
version; the next patch version then includes them.

(data-model-next)=
## Upcoming version

The next data model version is opened by the first accepted RFC that changes the data model:
*1.1 (draft)* for an additive change, *2.0 (draft)* otherwise. RFCs that would change it are listed
with their targets on the {doc}`RFC page <rfcs>`; none is accepted yet. It is released together
with the first storage format version that encodes it (see {ref}`contributing-versions`).

## Versions

| Data model | Storage formats | Status |
|------------|-----------------|--------|
| **1.0** | 0.1, 0.2, 0.3, **0.4** | current; patch releases: **1.0.1** ([text as released](https://github.com/scverse/spatialdata-spec/blob/data-model-1.0.1/data-model.md)), 1.0.0 ([text as released](https://github.com/scverse/spatialdata-spec/blob/data-model-1.0/data-model.md)) |

Data model 1.0 is the model as `spatialdata` has implemented it up to 0.8, described in
{doc}`data-model`; all storage formats so far encode it. Its patch releases differ only in
corrections and recommendations, so the same datasets are valid under each.

### Changes in 1.0.1

- Labels: a nonzero value denotes the same instance at every resolution level; each pixel of a
  lower-resolution level should take the value of one of the full-resolution pixels it covers
  ([#95](https://github.com/scverse/spatialdata-spec/pull/95)).
- Labels: values should be non-negative and smaller than 2<sup>53</sup>
  ([#100](https://github.com/scverse/spatialdata-spec/pull/100)).
