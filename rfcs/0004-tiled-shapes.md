---
rfc: 4
title: "Tiled and multiscale shapes"
authors: "Luca Marconato ([@LucaMarconato](https://github.com/LucaMarconato)); input from Nicolas Fernandez ([@cornhundred](https://github.com/cornhundred)), Ilan Gold, Marco Varrone, Mark Keller"
status: "draft"
type: "storage format"
created: 2026-10-27
---

# RFC 4: Tiled and multiscale shapes

> ⚠️ **Work in progress.** This RFC is not reviewed yet.

## Abstract

Sort shapes (cells) by tile, using a grid as in [RFC 3](0003-tiled-points.md) on their centroids, and
store the geometry as GeoArrow. For the table annotating the shapes, keep its rows in the order of the
shapes and store the expression matrix as CSR and CSC. Together this gives viewers like Celldega and
Vitessce what they need to load cells by tile and color them by gene. The index is optional, and only
suited to small shapes.

## Description

### Scope

- In: 2-D shapes (polygons, multipolygons, circles) much smaller than a tile, such as cells or nuclei;
  the table annotating them.
- Out: large shapes (tissue regions, anatomical annotations), see [When to use it](#when-to-use-it);
  multiscale levels: this version has a single level (see [Levels](#levels)).

### When to use it

This index is optional, and only suited to small shapes, such as cells or nuclei. It is not
recommended for shapes that are large compared to the tiles, such as anatomical structures or tissue
regions: their centroid says little about where they are, the margin (the largest overhang outside the
tile of the centroid, see [Spatial order](#spatial-order)) becomes large, and every query then reads
many tiles. Rule of thumb: use the index only if the shapes are smaller than a tile and more than 50% of
them lie entirely within the tile of their centroid; otherwise do not. Writers SHOULD check this and
choose the tile size accordingly.

For example, for the 399,000 cells of a 10x Atera kidney section (median width 8.7 µm, 90th percentile
14.2 µm), the fraction of cells entirely within the tile of their centroid is:

| Tile size | 6.7 µm | 13.4 µm | 26.7 µm | 53.5 µm | 107 µm |
| :- | :- | :- | :- | :- | :- |
| Cells within their tile | 0.8% | 13% | 43% | 68% | 83% |

Tiles of 53.5 µm or more suit these cells; tiles of the size used for the transcripts of the same
dataset (27 µm, see RFC 3) are borderline, and smaller ones do not.

### Spatial order

The grid, the metadata (`spatial_index`) and the tile index (`tile_offsets`) are those of RFC 3, with a
single level, applied to the centroids of the shapes. The level has no fraction `P` (the shapes are
not sampled), and there is no feature-major table:

```text
c_i = centroid(geometry_i)                 # circles: the center
k_i = ravel(floor((c_i − origin) / tile_size), grid_shape)
rows sorted by k_i
rows of tile k = [tile_offsets/0[k], tile_offsets/0[k + 1])
```

A shape may extend outside its tile. The writer records the largest overhang per axis, the *margin*,
in `spatial_index`, and readers grow the query box by it:

```text
margin_a = max_i max(c_i,a − bbox_min_i,a, bbox_max_i,a − c_i,a)     # per axis, in spatial_index
tiles to read = tiles intersecting [box_min − margin, box_max + margin]
```

`margin` is one value per axis, in the order of `axes`, in the coordinates of the element, like `origin`
and `tile_size`. Writers MUST NOT record a margin smaller than the largest overhang (readers would miss
shapes at the edges of a view); a larger margin is allowed, and only makes queries slower.

```json
"spatial_index": {
  "version": "0.1.0-draft",
  "axes": ["x", "y"],
  "levels": [{"origin": [0.0, 0.0], "tile_size": [53.5, 53.5], "grid_shape": [226, 132]}],
  "margin": [30.8, 21.9],
  "table": "table"
}
```

**The grid of the shapes.** Each element has its own, independent grid (RFC 3), chosen for its own data: the shapes
by the rule of [When to use it](#when-to-use-it), the points by their density (RFC 3, "Choosing the tile
size and the rates"). The two usually want different tile sizes (in the example above, about 27 µm for
the transcripts and 53.5 µm for the cells), and the grid of each element covers its own bounding box.
Several tiles can share a row group (Parquet) or a shard (Zarr).

### Geometry

GeoArrow in Parquet (`geometry_encoding="geoarrow"`) instead of WKB. A column that mixes Polygon and
MultiPolygon is written as MultiPolygon: code that handles MultiPolygon keeps working, and viewers
SHOULD draw all the parts of a MultiPolygon, not only the largest.

The commonly used columns SHOULD come first, the geometry, then the instance id and the columns used to
color or select the shapes, as in RFC 3 ("Order of the columns").

### Table annotating the shapes

```text
table.X               CSR (cells × genes)       # as today
table.layers["X_csc"] CSC (same values)         # gene-major: one gene for all cells in one read
```

Both are written by default. Celldega needs CSC to color cells by gene. Vitessce uses it for DotPlot
without memory spikes. The name of the CSC layer SHOULD be `X_csc` (other names, such as `csc_counts` in spatialdata-db, are allowed).

The table MUST annotate the shapes (its `region` is the shapes element, its `instance_key` the index of
the shapes); if it does not, this section does not apply, and making sure it does is the responsibility
of the user. When the shapes are indexed, the rows of the table SHOULD be in the order of the shapes, so
that the tile index also slices the table: the rows of tile $k$ in the table are
`[tile_offsets/0[k], tile_offsets/0[k + 1])`. `spatial_index` then names the table (`"table"`, above);
without it, readers join on the instance id.

> **TODO(Luca):** Is CSR + CSC a SpatialData rule, or an AnnData convention (Ilan)? An API in spatialdata, called by spatialdata-io
> readers?

### Levels

This version has a single level, the grid of level 0: zoomed out, a client shows fewer shapes by other
means. Options for a future version:

- none (Celldega aggregates when zoomed out: cells via CSC, hexagonal bins);
- simplified geometries per level;
- the centroids as points, with the levels of RFC 3.

### Limitations and possible extensions

The margin is a single maximum over all the shapes: a few large shapes make every query read more
tiles (in the kidney example with 6.7 µm tiles, a margin of 30.8 × 21.9 µm, 4 to 5 extra tiles on each
side). Possible extensions, not part of this version:

- shapes larger than a few tiles in a separate range of rows, or in a coarser level, with their own
  margin;
- a margin per tile;
- indexing by the overlap of the bounding box (each shape in the tile of the minimum corner of its
  bounding box, with a margin equal to the largest bounding box).

### File layout

As in RFC 3, the same in Parquet and in Zarr, but without the Parquet sidecar: in Parquet the shapes
MUST be a single file, as today, so the offsets are row numbers of that file (the 399,000 cells of the
kidney example take 69 MB).

```text
shapes/<name>/
├── zarr.json                      # attrs incl. spatial_index (+ margin)
└── spatial/
    ├── shapes.parquet             # rows sorted by tile, GeoArrow geometry, one file
    └── tile_offsets/0             # as in RFC 3
tables/<name>/
├── X/                             # CSR
└── layers/X_csc/                  # CSC
```

### Compatibility

Without `spatial_index` an element reads as today. An element with `spatial_index` is a new version of
the shapes format, not readable by older readers. GeoArrow needs a recent GeoPandas/pyarrow.

> **TODO(Luca):** the GeoArrow reader versions to require.

## Related work

:::{dropdown} Related formats

- Celldega ([#1251](https://github.com/scverse/spatialdata/discussions/1251),
  [PR #423](https://github.com/scverse/spatialdata-io/pull/423)): the same tile-major grid for
  transcripts and cells, `geoarrow.polygon`, `layers["X_csc"]`. Two differences from this RFC:
  - Celldega requires the cells to use the grid of the transcripts; here each element has its own,
    independent grid. This generalizes to several points elements with different bounds and densities
    (e.g. transcripts of several assays, or of several sections), and to several shapes elements (e.g.
    cells and nuclei), each with the tile size that suits its data.
  - Celldega writes one row group per tile, 400 tiles per file, so the cells of a large grid are split
    into several files (75 for the kidney cells on tiles of 53.5 µm). Here the tile index addresses
    rows, so a row group holds many tiles (see RFC 3, "Points as a tall table"), and the shapes fit in
    a single file.
- TissUUmaps: reads only CSC.

:::

:::{dropdown} Considered and not chosen

- The Parquet sidecar of RFC 3 (part files and their first rows): the shapes of a dataset fit in one
  Parquet file, so the row numbers are direct.
- A rule to find the table rows of shapes annotated only indirectly (e.g. a table annotating the cell
  labels, matched to the boundaries through a column): out of scope, the table must annotate the shapes.

:::

## Implementation

An experimental implementation (sorting by tile, GeoArrow, margin, table in the order of the shapes
with a CSC layer, a napari-spatialdata reader of the shapes in view) was tested on the 399,000 cells of
a 10x Atera kidney dataset: a box of 1 mm reads its cells in 21 ms instead of 0.22 s, and one gene for
all the cells takes 5 ms from CSC instead of 2.3 s from CSR.

> **TODO:** spatialdata (write sorted shapes, GeoArrow, CSC layer), spatialdata-io (PR #423), Celldega,
> Vitessce.

## Discussion

- [Options and proposal (Google Doc)](https://docs.google.com/document/d/1-lX85Qzm88qIprGJIW_IjUoi8LrCTZC8XXF22RZjqDk/edit),
  decisions 12 and 13 and the comment thread on shape tiling.

## References

- [RFC 3: Tiled and multiscale points](0003-tiled-points.md)
