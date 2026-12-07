---
rfc: 4
title: "Tiled and multiscale shapes"
authors: "Luca Marconato ([@LucaMarconato](https://github.com/LucaMarconato)), Jaspreet Ishar, Nicolas Fernandez ([@cornhundred](https://github.com/cornhundred)), Arne Defauw; input from Ilan Gold, Marco Varrone, Mark Keller"
status: "draft"
type: "storage format"
created: 2026-10-27
---

# RFC 4: Tiled and multiscale shapes

## Abstract

Sort shapes (cells) by tile, using a grid as in [RFC 3](0003-tiled-points.md) on their centroids, and
store the geometry as GeoArrow. For the table annotating the shapes, keep its rows in the order of the
shapes and store the expression matrix as CSR and CSC. Together this gives viewers what they need to load
cells by tile and color them by gene. The index is optional, and only suited to small shapes: shapes
whose size is small compared to the tiles, whatever their number.

:::{figure} img/0004-summary.svg
:alt: Overview of the spatial index of shapes. Left: 31 cells on a grid of 3 × 3 tiles; each cell belongs to the tile of its centroid, drawn as a dot. A view (dashed red) lies in tile 5; a large cell of tile 4 reaches into it, so the bounds of tile 4 (dotted, the bounding box of its shapes) meet the view as well as those of tile 5, and tiles 4 and 5 are shaded and read. Right, top: the shapes table, sorted by tile, with tile_offsets at the start of each tile; the rows of tiles 4 and 5 are shaded, and the 4 cells that meet the view are outlined in red, here and in the table below. Below it, the table annotating the shapes has its rows in the same order, so the same offsets slice it. Bottom: the expression matrix stored twice, as X in CSR, where the 4 rows of the 4 cells that meet the view are read together, and as layers["X_csc"] in CSC, where one gene is read for all the cells.

Overview of the spatial index of shapes; each part is described in the text.
:::

## Description

### Scope

- In scope: 2-D shapes (polygons, multipolygons, circles) much smaller than a tile, such as cells or nuclei;
  the table annotating them.
- Out of scope: large shapes (tissue regions, anatomical annotations), see [When to use it](#when-to-use-it);
  multiscale levels: this version has a single level (see [Limitations and possible extensions](#limitations-and-possible-extensions)).

### When to use it

The index, described in [Spatial order](#spatial-order), stores each shape in a tile of a grid, the
tile that contains its centroid. It rests on two assumptions:

- the centroid of a shape is representative of where the shape is;
- the shapes are small compared to the tiles: most of them lie within the tile of their centroid, and
  the others extend only a little, and rarely, beyond it. The more the shapes spill out of their
  tiles, the more tiles a query reads (see `tile_bounds/0` in [Spatial order](#spatial-order)).

The index is therefore optional, and suited only to small shapes, such as cells or nuclei, not to
shapes that are large compared to the tiles, such as anatomical structures or tissue regions.

Rule of thumb, which also chooses the tile size: use the index only if the shapes are smaller than a
tile and more than 50% of them lie entirely within the tile of their centroid. Writers SHOULD check
this, and choose the tile size with it. This is empirical advice from one dataset, and may change after
review and more testing.

For example, for the 399,000 cells of a 10x Atera kidney section (median width 8.7 µm, 90th percentile
14.2 µm), the fraction of cells entirely within the tile of their centroid is:

| Tile size | 6.7 µm | 13.4 µm | 26.7 µm | 38.1 µm | 53.5 µm | 107 µm |
| :- | :- | :- | :- | :- | :- | :- |
| Cells within their tile | 0.8% | 13% | 43% | 57% | 68% | 83% |

The smallest tile that satisfies the rule is about 38 µm, so tiles of 38 µm or more suit these cells. The transcripts of the same dataset want tiles of about
27 µm (RFC 3), where only 43% of the cells lie within their tile: this is why the shapes do not reuse
the grid of the points, and each element has its own (see "The grid of the shapes" in
[Spatial order](#spatial-order)).

### Spatial order

The shapes are sorted by tile, on a grid of a single level, and two arrays index the tiles:
`tile_offsets/0` gives the rows of each tile, and `tile_bounds/0` the bounding box of its shapes.
The `0` is the level. The shapes have a single level, level 0; the arrays are named by level for
consistency with RFC 3, where each level has its own arrays (`tile_offsets/<l>`). Aggregations, such
as hexagonal bins or simplified geometries, could be stored as additional levels in a future
extension (see [Limitations and possible extensions](#limitations-and-possible-extensions)). A
table may annotate the shapes (see [Table annotating the shapes](#table-annotating-the-shapes)).

**Tile of a shape.** Each shape belongs to the tile that contains its centroid (for a circle, its
center). The tiles are numbered as in RFC 3 ([Tiles ordering](0003-tiled-points.md#tiles-ordering)): in
C order over the axes, the last axis varying fastest (see the figure below).

**Rows.** The rows are sorted by tile id, so the shapes of each tile are consecutive rows.

**`tile_offsets/0`.** As in RFC 3 ([Tile index](0003-tiled-points.md#tile-index)): an integer array with
one entry per tile plus one. Entry $k$ is the first row of tile $k$, and the last entry is the number of
rows. Tile $k$ holds the rows from `tile_offsets/0[k]` up to, but not including, `tile_offsets/0[k + 1]`;
an empty tile has two equal entries. For example, with `tile_offsets/0` = [0, 3, 5, 9, 13, 17, 21, …],
tile 5 holds rows 17, 18, 19 and 20.

:::{figure} img/0004-tile-offsets.svg
:alt: Left: a grid of 3 × 3 tiles with axes (y, x), numbered 0 to 8 in C order; tile 7 is empty and tile 5, in the second row and third column, is shaded. Right: the 28 rows sorted by tile, with a bracket over the rows of each tile; tile 5 holds rows 17 to 20. Below, the array tile_offsets/0 = [0, 3, 5, 9, 13, 17, 21, 24, 24, 28], each entry pointing at the first row of its tile; entries 5 and 6 (17 and 21) are highlighted, the empty tile 7 has two equal entries (24, 24), and the last entry, 28, is the number of rows.

The rows of each tile, sorted by tile id, and `tile_offsets/0`.
:::

**`tile_bounds/0`.** A shape may extend outside the tile of its centroid, so the tiles that meet a view
do not always hold all the shapes that meet it. The *bounds* of a tile are the bounding box of all its
shapes, the union of their bounding boxes: the bounds of a tile MUST be equal to the bounding box of
its shapes. `tile_bounds/0` is a floating-point array of shape (number of
tiles, 2, number of axes): for each tile, the minimum, then the maximum, per axis in the order of
`axes`, in the coordinates of the element, like `origin` and `tile_size`. An empty tile has NaN.

The bounds of a tile stay close to the tile: a little beyond it where its shapes spill out, and
possibly inside it where the tile has few shapes. A large shape enlarges only the bounds of its own tile.

:::{figure} img/0004-tile-bounds.svg
:alt: Left: a grid of 2 × 2 tiles with the shapes of tiles 0, 1 and 2, each tile in its own color, and the bounds of each tile drawn as a dotted box of that color. The bounds of tiles 0 and 2 reach a little beyond their tile; a large cell of tile 1 extends the bounds of tile 1 down into tile 3. Tile 3 is empty. Right: the array tile_bounds/0, one row per tile with min x, min y, max x and max y: tile 0 (15, 14, 79, 104), tile 1 (132, 19, 195, 127), tile 2 (11, 121, 103, 186), and NaN for the empty tile 3.

The bounds of each tile, the bounding box of its shapes, and `tile_bounds/0`.
:::

**Metadata.** `spatial_index`, in the attributes of the element, as in RFC 3 with a single level, and
`table`, the name of the table annotating the shapes (see
[Table annotating the shapes](#table-annotating-the-shapes)):

```json
"spatial_index": {
  "version": "0.1.0-draft+parquet",
  "axes": ["x", "y"],
  "levels": [{"origin": [0.0, 0.0], "tile_size": [38.1, 38.1], "grid_shape": [309, 180]}],
  "table": "table"
}
```

`table` points from the shapes to the table. The table also has the usual SpatialData metadata that
points from the table to the shapes: `region`, `region_key` and `instance_key`. RFC 2,
[Instance-level linking](0002-instance-links.md) (early draft), will store all these relationships in a
uniform way.

**Compared with RFC 3:**

- the grid, the metadata (`spatial_index`) and the tile index (`tile_offsets`) are the same, with a
  single level;
- the level has no fraction `P`: the shapes are not sampled;
- each tile also records the bounding box of its shapes (`tile_bounds/0`), because a shape can extend
  outside its tile;
- there is no feature-major table: the features (e.g. the genes) are in the table annotating the
  shapes, not in the shapes.

**The grid of the shapes.** Each shapes element (the SpatialData term for a collection of shapes, such
as the cell boundaries of a section) has its own, independent grid (RFC 3), chosen for its own data: the shapes by the rule of [When to use it](#when-to-use-it), the points by their density (RFC 3,
"Choosing the tile size and the rates"). The two usually want different tile sizes (in the kidney
example of [When to use it](#when-to-use-it), about 27 µm for the transcripts and 38 µm for the
cells), and the grid of each element covers its own bounding box. Several tiles can share a row group
(Parquet) or a shard (Zarr) (see [File layout](#file-layout) for the size of the row groups).

### Geometry

GeoArrow in Parquet (`geometry_encoding="geoarrow"`) instead of WKB. A column that mixes Polygon and
MultiPolygon is written as MultiPolygon: code that handles MultiPolygon keeps working, and viewers
SHOULD draw all the parts of a MultiPolygon, not only an approximation or the largest.

The commonly used columns SHOULD come first, the geometry, then the instance id and the columns used to
color or select the shapes, as in RFC 3 ("Order of the columns").

### Table annotating the shapes

```text
table.X               CSR (cells × genes)       # as today
table.layers["X_csc"] CSC (same values)         # gene-major: one gene for all cells in one read
```

Both are written by default. The name of the CSC layer SHOULD be `X_csc` (other names, such as
`csc_counts` in spatialdata-db, are allowed). Making this name uniform could be a follow-up across the
scverse community, for instance in AnnData rather than in SpatialData.

The table is optional; this section applies only when it is present. The table MUST then annotate the
shapes (its `region` is the shapes element, its `instance_key` the index of the shapes); making sure it
does is the responsibility of the user. When the shapes are indexed, the rows of the table SHOULD be in
the order of the shapes, so that the tile index also slices the table: the rows of tile $k$ in the
table are `table[tile_offsets/0[k] : tile_offsets/0[k + 1]]`, as for the shapes. `spatial_index` then
names the table (`"table"`, above).

To know whether the rows match, a reader compares the instance ids of the table with the index of the
shapes: a comparison, not a join. RFC 2 will offer a mechanism to record whether they match.

### File layout

As in RFC 3, the same in Parquet and in Zarr. As in RFC 3, an element is stored in one format only,
Parquet or Zarr, and the `version` of `spatial_index` ends with that format: `+parquet` or `+zarr`
(above, `0.1.0-draft+parquet`).

In Parquet, the shapes MUST be a single file, as SpatialData writes them today. The offsets are then
row numbers of that file: a reader reads the rows of a tile directly, and the footer of the file says
which row groups hold them.

This avoids the Parquet sidecar of RFC 3. In RFC 3 the points may be split into several part files, so
the offsets count rows across all the files, and the sidecar lists the files and the first row of each,
to find the file that holds a row. With a single file there is nothing to map: no extra file to write
and keep in sync with the data, and no extra step for readers. A single file is enough for shapes.
Several files help to write in parallel, or when the data is very large: a points element can have
hundreds of millions of rows. Shapes are far fewer, one per cell or nucleus: the 399,000 cells of the
kidney example in [When to use it](#when-to-use-it) take 39 MB in GeoArrow (69 MB as distributed, in
WKB), a file that one process writes in a few seconds.

A reader does not download the whole file, also over HTTP: it fetches the footer of the file (its last
few kilobytes, one or two requests), which gives the byte range of each row group and column, then
fetches with range requests only the row groups that hold the tiles it needs. Splitting the shapes into
several files would add requests, one more footer per file.

The cost of opening an element over a network (the metadata of `tile_offsets/0` and `tile_bounds/0`, the
footer) is larger than that of a small query. As in RFC 3 ("Reading"), writers SHOULD consolidate the
Zarr metadata, and readers SHOULD open an element once and keep it open across queries.

A reader cannot fetch less than one column of a row group, so the size of the row groups sets how much
a small view downloads. The row groups of the shapes SHOULD therefore be smaller than those of the
points (RFC 3, 100,000 to 1,000,000 rows): about 5,000 shapes, about 0.5 MB for the kidney cells
(about 100 bytes per cell), starting at the start of a tile. On the kidney cells, a view of
100 µm × 100 µm then reads about 1 MB in 2 row groups, against 1.3 MB with 10,000 shapes and 9.6 MB
with 100,000; smaller row groups read little less, and the footer grows (180 kB with 1,000 shapes, 38 kB
with 5,000). This value comes from benchmarks on one dataset, and may change after more benchmarks and
adoption. In Zarr, the chunks of the shapes follow the same advice.

```text
shapes/<name>/
├── zarr.json                      # attrs incl. spatial_index
└── spatial/
    ├── shapes.parquet             # rows sorted by tile, GeoArrow geometry, one file
    ├── tile_offsets/0             # as in RFC 3; level 0, the only level
    └── tile_bounds/0              # bounding box of the shapes of each tile
tables/<name>/
├── X/                             # CSR
└── layers/X_csc/                  # CSC
```

### Compatibility

Without `spatial_index` an element reads as today. An element with `spatial_index` is a new version of
the shapes format (see the versions of SpatialData), which older readers cannot read. The changes:

1. **Metadata.** The attributes of the element gain `spatial_index`, and the shapes move to
   `spatial/shapes.parquet`, next to `tile_offsets/0` and `tile_bounds/0` (see
   [File layout](#file-layout)).
2. **The spatial index can be ignored.** A reader that does not use it only needs to parse the new
   metadata and to find the shapes at their new location: it reads all the shapes from
   `spatial/shapes.parquet` (sorted by tile) as one table, as today.
3. **GeoArrow instead of WKB.** The geometry is encoded as GeoArrow by default, instead of WKB (see
   [Geometry](#geometry)). SpatialData can already write and read both encodings; implementers are
   encouraged to add tests for GeoArrow.

### Limitations and possible extensions

A query checks the bounds of every tile. This is fast for the grids of the rule of thumb (tens of
thousands of tiles), and a reader can cache them. Possible extensions, not part of this version:

- shapes larger than a few tiles in a separate range of rows, or in a coarser level;
- a hierarchy over the bounds of the tiles (as in an R-tree), for grids of millions of tiles;
- representations for zoomed-out views. Zoomed out, a client shows fewer shapes by other means: for
  example, Celldega aggregates the cells into hexagonal bins, colored by gene with CSC. Such
  aggregations could be stored as additional levels, each with its own `tile_offsets/<l>` and
  `tile_bounds/<l>`. Candidates: aggregations, such as hexagonal bins; simplified geometries; the
  centroids as points, with the levels of RFC 3.

### Writing and querying

:::{dropdown} Pseudo-code for a writer and a reader

This section shows, in Python-like pseudo-code, how a writer builds the format above and how a reader
uses it. In the code, `tile_offsets` and `tile_bounds` stand for the arrays `tile_offsets/0` and
`tile_bounds/0`.

A writer:

```python
c = centroid(geometry)                               # 1. one point per shape
t = floor((c - origin) / tile_size)                  # 2. the tile of each shape, one integer per axis
k = ravel_multi_index(t, grid_shape)                 # 3. the tile id of each shape, in C order
order = argsort(k, stable=True)
shapes, k = shapes[order], k[order]                  # 4. the rows, sorted by tile id
tile_offsets = searchsorted(k, arange(n_tiles + 1))  # 5. the first row of each tile, then the end
for j in range(n_tiles):                             # 6. the bounds of each tile
    rows = shapes[tile_offsets[j] : tile_offsets[j + 1]]
    tile_bounds[j] = total_bounds(rows.geometry)     #    NaN if the tile is empty
```

1. The centroid stands for the shape when choosing its tile (for a circle, its center).
2. Dividing by the tile size and rounding down gives the position of the tile along each axis, e.g.
   (1, 2).
3. `ravel_multi_index` (as in NumPy) turns that position into one number, the last axis varying
   fastest: on a grid of shape (3, 3), (1, 2) becomes 1 · 3 + 2 = 5.
4. Sorting by tile id puts the shapes of each tile next to each other; a stable sort keeps their
   original order within a tile.
5. For each tile id `j`, the first row whose tile id is at least `j`; for `j = n_tiles`, the number of
   rows.
6. The smallest box that contains all the shapes of the tile (`total_bounds`, as in GeoPandas).

A reader, for one tile `j`, and for the shapes that meet a box (see the figure above):

```python
tile_j = shapes[tile_offsets[j] : tile_offsets[j + 1]]             # 7. the rows of tile j
tiles = [j for j in range(n_tiles) if meets(tile_bounds[j], box)]  # 8. tiles that may hold a shape in the box
in_box = [s for j in tiles                                         # 9. their rows, in one pass,
          for s in shapes[tile_offsets[j] : tile_offsets[j + 1]]   #    keeping the shapes
          if meets(s.geometry, box)]                               #    that meet the box
```

7. The slice stops just before the first row of the next tile (end excluded, as in Python).
8. A shape that meets the box has its bounding box inside the bounds of its tile, so its tile is kept;
   the bounds of an empty tile (NaN) meet nothing. `tile_bounds/0` is small (one box per tile), so the
   reader reads it once, before any shape.
9. A kept tile may also hold shapes outside the box, which the reader drops. Nearby tiles are close in
   C order, so their rows are close in the file.

On the kidney cells of [When to use it](#when-to-use-it) (tiles of 53.5 µm), a view of 100 µm × 100 µm
meets 6.2 tiles on average and reads 6.4 with the bounds per tile. A single margin for all the tiles,
the largest distance from a centroid to the edge of its shape (30.8 µm × 21.9 µm, set by a few cells:
99.9% of them are within 14 µm), would read 11.2 tiles.

:::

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

- One margin for the whole element, by which every query grows its box: simpler, but a few large
  shapes make every query read more tiles (11.2 instead of 6.4 in the kidney example above).
- Indexing by the minimum corner of the bounding box, with a margin equal to the largest bounding box:
  the same problem with large shapes.
- The Parquet sidecar of RFC 3 (part files and their first rows): the shapes of a dataset fit in one
  Parquet file, so the row numbers are direct.
- A rule to find the table rows of shapes annotated only indirectly (e.g. a table annotating the cell
  labels, matched to the boundaries through a column): out of scope, the table must annotate the shapes.

:::

## Implementation

An experimental implementation of this version (sorting by tile, `tile_bounds/0`, GeoArrow in a single
file, table in the order of the shapes with a CSC layer, a napari-spatialdata reader of the shapes in
view) was tested on the 399,000 cells of a 10x Atera kidney dataset, on a local disk: a box of 1 mm
reads its cells in 19 ms instead of 0.37 s, and one gene for all the cells takes 50 ms from CSC instead
of 2.9 s from CSR.

Implementations and prototype implementations, in libraries (e.g. spatialdata, spatialdata-io) or in
viewers (e.g. Celldega, Vitessce), are welcome: please add links to them here as they become
available.

## Discussion

- [Original proposal by Celldega](https://github.com/scverse/spatialdata/discussions/1251), September 2026.
- [Options and proposal (Google Doc)](https://docs.google.com/document/d/1-lX85Qzm88qIprGJIW_IjUoi8LrCTZC8XXF22RZjqDk/edit),
  decisions 12 and 13 and the comment thread on shape tiling.
- [Spatial tiling of vector data compatible with Celldega (Zulip)](https://scverse.zulipchat.com/#narrow/channel/443514-spatialdata-dev/topic/Spatial.20Tiling.20of.20vector.20data.20compatible.20with.20Celldega/with/643794019)

## References

- [RFC 3: Tiled and multiscale points](0003-tiled-points.md)
