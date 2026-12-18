---
rfc: 8
title: "Semantic conventions for multiple segmentations and their quality control"
authors: "Luis Heinzlmeier ([@LuisHeinzlmeier](https://github.com/LuisHeinzlmeier)), Daria Lazic ([@LazDaria](https://github.com/LazDaria)), Alex Lederer ([@arl94](https://github.com/arl94)), Amirhossein Nilchi ([@nilchia](https://github.com/nilchia)), [@SanArfin](https://github.com/SanArfin)"
status: "draft"
type: "semantics"
created: 2026-12-17
---

# RFC 8: Semantic conventions for multiple segmentations and their quality control

## Abstract

Segmentation and quality-control tools for spatial transcriptomics each use their own output format. 
This makes it hard to compare the quality of different segmentations. 
This RFC proposes conventions for storing several segmentation results of the same section in one SpatialData object. 
Each segmentation result gets a name, and everything that belongs to it carries this name.
Segmentation tools differ in what they output: some, for example, return cell boundaries, while others only return transcript assignments.
A segmentation result may therefore not hold every element, but every element it holds must meet certain conditions.
Elements of a segmentation result and its quality-control metrics go to fixed places and follow a predefined naming convention.
With this standard, we hope to help everyone who relies on good segmentation results.

:::{figure} img/0008-summary.svg
:alt: Three segmentation results, vendor, proseg and segger, in one SpatialData object. Top: the transcripts, shared by all segmentations and never filtered, with one column per segmentation, cell_id_vendor, cell_id_proseg and cell_id_segger. Each column is counted into its own table, table_cell_vendor, table_cell_proseg and table_cell_segger. The tables of vendor and proseg link through region to their own outlines, cell_boundaries_vendor and cell_boundaries_proseg; the table of segger links through region to the outlines of the vendor. Bottom: nucleus_boundaries_vendor, whose columns cell_id_vendor and cell_id_proseg give the cell of each nucleus in both segmentations.

Three segmentation results in one SpatialData object: they share the transcripts, and each has its own table. A method without outlines of its own (here `segger`) links to those of another segmentation.
:::

## Description

### Problems

There is no standard yet for storing segmentation results and their quality control. Agreeing on one would help benchmarking and many other downstream tasks.

- Segmentation and QC tools each return their outputs in a different format.
- Segmentation methods differ in what they return:
  - some return cell boundaries, others only transcript assignments or counts,
  - some filter or reposition transcripts, so the original transcripts get lost.
- There is no standard way to store multiple segmentations and their QC in one SpatialData object.
- There are no shared functions to export a SpatialData object as input for a segmentation method, or to add a method's output back to it.

### Use cases

- Compare segmentation methods on the same section, with the same QC applied to each.
- Filter cells with one threshold that means the same thing for every segmentation.
- Trace any count in a matrix back to the transcripts it came from.

### Scope

Imaging-based, molecule-resolved data (Xenium, Atera, CosMx and MERSCOPE).
Bin-based data (Visium HD, Stereo-seq) could also be covered by extending these conventions.

## Data model

### 1. The segmentation result is the central unit

Each segmentation result has a name, the method in lower case, or vendor for the instrument's own segmentation: `vendor`, `proseg`, `baysor`, `cellpose`, … (repeated runs, e.g. sampling from Proseg's probabilities, could be named `<method><n>`, e.g. `proseg1`, `proseg2`).

Every element that belongs to a segmentation carries its name.
No element is required: a segmentation result contains its method's own outputs and can reuse elements of other segmentation results through links.
Every name is reserved, though: an element stored under one must follow the rules below.
A future `validate(sdata)` could check most of them automatically.

| Element | Name | Content |
| --- | --- | --- |
| Tables | `table_cell_<method>` | Cell × gene counts |
| | `table_nucleus_<method>` | Nucleus × gene counts |
| Shapes | `cell_boundaries_<method>` | Cell outlines, indexed by cell ID |
| | `nucleus_boundaries_<method>` | Nucleus outlines, indexed by nucleus ID |
| Labels | `cell_labels_<method>` | Rasterised cell outlines |
| | `nucleus_labels_<method>` | Rasterised nucleus outlines |
| Points columns | `transcripts["cell_id_<method>"]` | Cell of each transcript |
| | `transcripts["nucleus_id_<method>"]` | Nucleus of each transcript |
| | `transcripts["x_<method>"]`, `transcripts["y_<method>"]` | New transcript coordinates, if the method moves transcripts |

Shapes are the main representation of a segmentation, because polygons can overlap. Labels hold one cell per pixel, so they lose information where cells overlap.

### 2. Tables are linked to shapes

`table_cell_<method>` annotates cell outlines through SpatialData's existing link: `region = "cell_boundaries_<method>"`, `region_key = "region"`, `instance_key = "cell_id"`.
A method that outputs no outlines may link to the outlines it started from instead, e.g. `region = "cell_boundaries_vendor"`.
A table without a link is allowed, but a link is strongly recommended.
Likewise, `table_nucleus_<method>` annotates `nucleus_boundaries_<method>`.
Nuclei point to their cell through `cell_id_<method>`, so a cell may have zero, one or more nuclei.
Because outlines can be borrowed, tools find a segmentation's outlines through the table's `region`, not by name.

### 3. Transcripts are never removed

All transcripts from the instrument stay in `transcripts`. Instead of being filtered, they are described:

- Required (when the matching table exists): `cell_id_<method>` / `nucleus_id_<method>`, or NaN if the transcript is in no cell. IDs are strings as the method delivered them, stored as a categorical.
- Optional: `assign_prob_<method>` for methods that report an assignment probability (Proseg, Baysor).
- Optional: `x_<method>`, `y_<method>` (and `z_<method>` in 3D) for methods that give transcripts new coordinates. The original `x`, `y`, `z` stay unchanged, so the measured and the moved position can be compared.

### 4. `cell_id` and `nucleus_id` drive the counts

`table_cell_<method>.X` always holds the counts aggregated from the transcripts. For methods with hard assignments, the count of gene `g` in cell `c` equals the number of transcripts with `cell_id_<method> == c` and `feature_name == g`. The same holds for `table_nucleus_<method>` and `nucleus_id_<method>`.

### 5. Where QC metrics go

| Level | Scope | Location | Examples |
| --- | --- | --- | --- |
| Pixel | shared | Images (continuous maps), Labels (masks) | `spoqc_hqpr_<stain>`, `spoqc_qv_density`, ovrlpy VSI |
| | per segmentation | Images or Labels with `_<method>` | `spoqc_hqcr_proseg`, `spoqc_mask_proseg` |
| Transcript | shared | `transcripts` columns | `qv` |
| | per segmentation | `transcripts` columns with `_<method>` | `assign_prob_proseg` |
| Cell | per segmentation | `table_cell_<method>.obs` | `cell_area`, `spoqc_border`, `segtraq_contamination` |
| Gene | shared | `table_cell_<method>.var` of every segmentation table (same values copied into each) | `feature_type`, signal vs negative control probes |
| | per segmentation | `table_cell_<method>.var` | `segtraq_pct_unassigned`, `spoqc_morans_i` |
| Section | per segmentation | `table_cell_<method>.uns["qc"]` | % unassigned transcripts, clustering stability, n cells |

QC columns start with the QC tool (`spoqc_`, `segtraq_`, `baysor_`, …) and end with the segmentation name where they depend on one, e.g. `spoqc_border`, `spoqc_hqcr_proseg`. A column with the same name must mean the same thing (same computation, same unit) in every table, so that one threshold can filter all segmentations.

### Example

```
SpatialData object
├── Images
│     ├── 'morphology_focus'
│     ├── 'spoqc_hqpr_dapi'            (shared)
│     ├── 'spoqc_hqcr_vendor'          (per segmentation)
│     └── 'spoqc_hqcr_proseg'          (per segmentation)
├── Points
│     └── 'transcripts'   x, y, z, feature_name, qv, transcript_id,
│                         overlaps_nucleus, cell_id_vendor, cell_id_proseg,
│                         nucleus_id_vendor, assign_prob_proseg, x_proseg, y_proseg
├── Shapes
│     ├── 'nucleus_boundaries_vendor'   cell_id_vendor, cell_id_proseg
│     ├── 'cell_boundaries_vendor'
│     └── 'cell_boundaries_proseg'
└── Tables
      ├── 'table_cell_vendor'   → cell_boundaries_vendor
      └── 'table_cell_proseg'   → cell_boundaries_proseg
```

## Open questions

1. 3D: Proseg, Baysor and Cellpose can output outlines or masks per z-layer. How should per-layer outlines be stored?
2. Overlapping cells: shapes can overlap, labels cannot. How should overlaps be stored in labels?
3. Masks and polygons of the same segmentation should agree: a transcript should fall into the same cell whether it is looked up in the labels or in the shapes. `to_polygons()` currently breaks this ([scverse/spatialdata#1301](https://github.com/scverse/spatialdata/issues/1301)).
4. Where should io functions live? During the OpenProblems.Bio x SpaceHack 5.0 hackathon, we drafted readers. Options:
   1. the segmentation tools adopt these conventions and write them themselves,
   2. `spatialdata-io`,
   3. a separate package.

   Options 2 and 3 must follow every tool release. To reduce this burden, a release could trigger an agent that updates the reader, merged automatically if tests pass and marked as automatically maintained.

We warmly welcome your feedback. Created with ❤️ for the spatial omics community.

## References

- Baysor: https://kharchenkolab.github.io/Baysor/
- Baysor outputs: https://kharchenkolab.github.io/Baysor/latest/outputs/
- Cellpose 3D: https://cellpose.readthedocs.io/en/latest/do3d.html
- Cellpose outputs: https://cellpose.readthedocs.io/en/latest/outputs.html
- Proseg: https://github.com/dcjones/proseg
- Segger: https://www.biorxiv.org/content/10.1101/2025.03.14.643160
- SegTraQ issue #195: https://github.com/LazDaria/SegTraQ/issues/195
- SegTraQ preprint: https://www.biorxiv.org/content/10.64898/2026.12.08.772380v1
- sopa: https://gustaveroussy.github.io/sopa/
- SpatialData tables: https://spatialdata.scverse.org/en/stable/tutorials/notebooks/notebooks/examples/tables.html
- spoQC: https://github.com/heylf/spoQC
- Xenium Ranger import-segmentation: https://www.10xgenomics.com/support/software/xenium-ranger/latest/analysis/XR-import-segmentation