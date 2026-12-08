# RFC 6: Multiple cell segmentations and their quality control in one SpatialData object

Dec 8, 2026 · @Luis

| Field | Value |
| --- | --- |
| Type | Data model (conventions on existing elements) |
| Authors | \[names\] |
| Status | Idea |
| Created | 2026-12-08 |

## Abstract

Tools for segmenting spatial transcriptomics data, and tools for checking its quality, each return their results in a different format. This makes it hard to compare the quality of different segmentations. This RFC proposes conventions for storing several segmentation results of the same section in one SpatialData object. Everything is organised around a **named segmentation result**. For each one we record the priors it used and the cells it produced. QC metrics go to fixed places by level: pixel, transcript, cell, gene and section. For consistency, names use the QC tool as a prefix and the segmentation as suffix.

## Description

### Problems

1. **Outputs differ between tools.** Cellpose returns a label image only. Baysor returns per-transcript assignments with confidences and GeoJSON polygons. Proseg 3 writes SpatialData, but with generic names (`cell_boundaries`, `table`). Segger assigns transcripts but draws no boundaries.
2. **Several segmentations per section collide.** Generic element names allow only one segmentation per object.
3. **Priors are invisible.** Proseg needs nuclei and Segger needs polygons; Baysor can use a mask or ID column. Which inputs a result was based on is not recorded anywhere.
4. **Transcripts are filtered inconsistently.** Tools drop low-quality or control transcripts from the points but not from the count matrix (SegTraQ #195), which biases QC metrics.
5. **QC metrics have no fixed place.** Pixel maps, per-cell scores, per-gene values and section summaries end up in temporary files, in `obs` without prefixes, or nowhere.

### Use cases

- Compare segmentation methods on the same section, with the same QC applied to each.
- Filter cells with one threshold that means the same thing for every segmentation.
- Trace any count in a matrix back to the transcripts it came from.

### Scope

Imaging-based, molecule-resolved data (Xenium, Atera, CosMx and MERSCOPE). Bin-based data (Visium HD, Stereo-seq) could also be covered by extending these conventions.

## Data model

### 1. The segmentation result is the central unit

Each segmentation result has a **name**, the method in lower case, or vendor for the instrument's own segmentation: `vendor`, `proseg`, `baysor`, `cellpose`, … (repeated runs, e.g. sampling from Proseg's probabilities, could be named `<method><n>`, e.g. `proseg1`, `proseg2`).

Every element that belongs to a segmentation carries its name:

| Element | Name | Content |
| --- | --- | --- |
| Shapes | `cell_boundaries_<method>` | Output cell outlines, indexed by cell ID |
| Table | `table_<method>` | Cell × gene counts for those cells |
| Points column | `transcripts["cell_id_<method>"]` | Cell of each transcript |
| Labels (optional) | `cell_labels_<method>` | Rasterised output outlines, if a tool needs a mask |

### 2. Tables are linked to the output shapes

`table_<method>` annotates `cell_boundaries_<method>` through SpatialData's existing link: `region = "cell_boundaries_<method>"`, `region_key = "region"`, `instance_key = "cell_id"`.

- Every `cell_id` in the table must exist in the shapes index, and vice versa.
- `TableModel.parse` does not check this, so a validator must.

### 3. Transcripts are never removed

All transcripts from the instrument stay in `transcripts`. Instead of being filtered, they are described:

- `cell_id_<method>`: the cell ID, or NaN if the transcript is in no cell. IDs are strings as the method delivered them, stored as a categorical.
- Optional: `assign_prob_<method>` for methods that report an assignment probability (Proseg, Baysor).

### 4. `cell_id` drives the counts

`table_<method>.X` holds the counts for the cells in `cell_boundaries_<method>`. For methods with hard assignments, the count of gene `g` in cell `c` equals the number of transcripts with `cell_id_<method> == c` and `feature_name == g`. A validator can check this.

### 5. The `segmentations` table

One table, `sdata.tables["segmentations"]`, explains every segmentation in the object: one row per segmentation, not linked to any element.

| Column | Example | Meaning |
| --- | --- | --- |
| `segmentation` (index) | `proseg` | Name |
| `prior1`, `prior2` | `transcripts:overlaps_nucleus`, NaN | Prior used: element name, `element:column`, or NaN for none |

### 6. Where QC metrics go

| Level | Location | Examples |
| --- | --- | --- |
| Pixel, shared | Images (continuous maps), Labels (masks) | `spoqc_hqpr_<stain>`, `spoqc_qv_density`, ovrlpy VSI |
| Pixel, per segmentation | Images or Labels with `_<method>` | `spoqc_hqcr_proseg`, `spoqc_mask_proseg` |
| Transcript, shared | `transcripts` columns | `qv` |
| Transcript, per segmentation | `transcripts` columns with `_<method>` | `cell_id_proseg`, `assign_prob_proseg` |
| Cell | `table_<method>.obs` | `cell_area`, `spoqc_border`, `segtraq_contamination` |
| Gene, shared | `table_<method>.var` of every segmentation table (same values copied into each) | `feature_type`, signal vs negative control probes |
| Gene | `table_<method>.var` | `segtraq_pct_unassigned`, `spoqc_morans_i` |
| Section | `table_<method>.uns["qc"]` | % unassigned transcripts, clustering stability, n cells |

QC columns start with the QC tool (`spoqc_`, `segtraq_`, `baysor_`, …) and end with the segmentation name where they depend on one, e.g. spoqc\_border, spoqc\_hqcr\_proseg. A column with the same name must mean the same thing (same computation, same unit) in every table, so that one threshold can filter all segmentations.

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
│                         overlaps_nucleus, cell_id_vendor, cell_id_proseg, assign_prob_proseg
├── Shapes
│     ├── 'nucleus_boundaries_vendor'  (prior)
│     ├── 'cell_boundaries_vendor'
│     └── 'cell_boundaries_proseg'
└── Tables
      ├── 'segmentations'              (one row per segmentation)
      ├── 'table_vendor'   → cell_boundaries_vendor
      └── 'table_proseg'   → cell_boundaries_proseg
```

## Storage format

No new element types or on-disk structures. The proposal consists of naming conventions, column conventions and one extra table:

- `segmentations` is stored as a table without a region link, with `obs` holding the rows and zero variables. Writing and reading a zero-variable table must be tested with current SpatialData versions.
- Readers that do not know these conventions see ordinary images, points, shapes and tables.
- Existing objects can be migrated by renaming the instrument's elements (`cell_boundaries` → `cell_boundaries_vendor`, `table` → `table_vendor`, `cell_id` → `cell_id_vendor`) and adding the `segmentations` table.

## Implementation

- `spatialdata-io` draft PR (LuisHeinzlmeier/spatialdata-io#1):
  - `add_segmentation(sdata, method, path)` and `read_proseg`;
  - adds `cell_id_<method>`, `cell_boundaries_<method>` and `table_<method>`.
- Planned:
  - readers for Baysor, Segger and Cellpose;
  - filling the `segmentations` table;
  - `validate(sdata)` for ID links, prior pointers and counts vs `cell_id`.

## Discussion

Open questions:

1. Should the instrument's segmentation be renamed (`vendor`), or keep generic names?
2. 3D results: keep only 2D outlines, or also per-z polygons?
3. Methods without boundaries (Segger): store computed hulls?
4. Extension to bin-based platforms.

## References

- Xenium Ranger import-segmentation: https://www.10xgenomics.com/support/software/xenium-ranger/latest/analysis/XR-import-segmentation
- Proseg: https://github.com/dcjones/proseg
- Baysor: https://kharchenkolab.github.io/Baysor/
- Cellpose outputs: https://cellpose.readthedocs.io/en/latest/outputs.html
- Segger: https://www.biorxiv.org/content/10.1101/2025.03.14.643160
- sopa: https://gustaveroussy.github.io/sopa/
- SegTraQ issue #195: https://github.com/LazDaria/SegTraQ/issues/195
- spoQC: https://github.com/heylf/spoQC
- SpatialData tables: https://spatialdata.scverse.org/en/stable/tutorials/notebooks/notebooks/examples/tables.html
