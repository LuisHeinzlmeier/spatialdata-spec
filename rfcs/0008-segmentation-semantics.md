---
rfc: 8
title: "Semantic conventions for multiple segmentations and their quality control"
authors: "Luis Heinzlmeier ([@LuisHeinzlmeier](https://github.com/LuisHeinzlmeier)), Daria Lazic ([@LazDaria](https://github.com/LazDaria)), Alex Lederer ([@arl94](https://github.com/arl94)), Amirhossein Nilchi ([@nilchia](https://github.com/nilchia)), [@SanArfin](https://github.com/SanArfin)"
status: "draft"
type: "data model"  # conventions on existing elements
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

### Compatibility

Nothing changes on disk, so existing readers still work. Only code that uses the old names (e.g. `sdata["table"]`) must switch to the `*_vendor` names after migration.

## Data model

### 1. The segmentation result is the central unit

Each segmentation result has a name, the method in lower case, or vendor for the instrument's own segmentation: `vendor`, `proseg`, `baysor`, `cellpose`, … (repeated runs, e.g. sampling from Proseg's probabilities, could be named `<method><n>`, e.g. `proseg1`, `proseg2`).

Every element that belongs to a segmentation carries its name. Only the table and the cell column on the transcripts are required. Every name is reserved: an element that uses one must follow its rules.

| Element | Name | Content | Required |
| --- | --- | --- | --- |
| Table | `table_<method>` | Cell × gene counts | yes |
| Points column | `transcripts["cell_id_<method>"]` | Cell of each transcript | yes |
| Shapes | `cell_boundaries_<method>` | Output cell outlines, indexed by cell ID | recommended |
| Points columns | `transcripts["x_<method>"]`, `transcripts["y_<method>"]` | New transcript coordinates, if the method moves transcripts | optional |
| Labels | `cell_labels_<method>` | Rasterised output outlines, if a tool needs a mask | optional |
| Shapes | `nucleus_boundaries_<method>` | Nucleus outlines, indexed by nucleus ID | optional |
| Points column | `transcripts["nucleus_id_<method>"]` | Nucleus of each transcript | optional |
| Table | `table_nucleus_<method>` | Nucleus × gene counts, if a method reports them | optional |
| Labels | `nucleus_labels_<method>` | Rasterised nucleus outlines | optional |

Shapes are the main representation of a segmentation, because polygons can overlap. Labels hold one cell per pixel, so they lose information where cells overlap.

### 2. Tables are linked to shapes

`table_<method>` annotates cell outlines through SpatialData's existing link: `region = "cell_boundaries_<method>"`, `region_key = "region"`, `instance_key = "cell_id"`. A method that outputs no outlines may link to the outlines it started from instead, e.g. `region = "cell_boundaries_vendor"` or `"nucleus_boundaries_vendor"`. A table without a link is allowed, but a link is strongly recommended.

- If the table is linked, every `cell_id` in the table must exist in the shapes index. The shapes may contain more cells than the table.
- Tools find a segmentation's outlines through the table's `region`, not by name. Shape-based QC, e.g. `cell_area`, describes the linked outlines.
- `TableModel.parse` does not check this, so a validator must.

### Nuclei

Nucleus outlines are named after the method that produced the nuclei, e.g. `nucleus_boundaries_vendor`, also when another method uses them. For each cell segmentation that uses them, they get a column `cell_id_<method>` with the cell of each nucleus, e.g. `cell_id_vendor`, `cell_id_proseg`. So a cell can have no nucleus, one or several. `transcripts["nucleus_id_<method>"]` holds the nucleus of each transcript, or NaN if the transcript is in no nucleus. `table_nucleus_<method>` annotates `nucleus_boundaries_<method>` in the same way as cell tables.

### 3. Transcripts are never removed

All transcripts from the instrument stay in `transcripts`. Instead of being filtered, they are described:

- `cell_id_<method>`: the cell ID, or NaN if the transcript is in no cell. The cells and counts of `table_<method>` must match this assignment. IDs are strings as the method delivered them, stored as a categorical.
- Optional: `assign_prob_<method>` for methods that report an assignment probability (Proseg, Baysor).
- Optional: `x_<method>`, `y_<method>` (and `z_<method>` in 3D) for methods that give transcripts new coordinates. The original `x`, `y`, `z` stay unchanged, so the measured and the moved position can be compared.

### 4. `cell_id` drives the counts

`table_<method>.X` holds the counts for the cells in `cell_boundaries_<method>`. For methods with hard assignments, the count of gene `g` in cell `c` equals the number of transcripts with `cell_id_<method> == c` and `feature_name == g`. A validator can check this.

We ensure that `X` always holds these aggregated counts. Other counts from a tool (e.g. expected counts) go to `layers`, under any name.

### 5. Where QC metrics go

| Level | Location | Examples |
| --- | --- | --- |
| Pixel, shared | Images (continuous maps), Labels (masks) | `spoqc_hqpr_<stain>`, `spoqc_qv_density`, ovrlpy VSI |
| Pixel, per segmentation | Images or Labels with `_<method>` | `spoqc_hqcr_proseg`, `spoqc_mask_proseg` |
| Transcript, shared | `transcripts` columns | `qv` |
| Transcript, per segmentation | `transcripts` columns with `_<method>` | `cell_id_proseg`, `assign_prob_proseg`, `x_proseg`, `y_proseg` |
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
│                         overlaps_nucleus, cell_id_vendor, cell_id_proseg,
│                         nucleus_id_vendor (optional), assign_prob_proseg (optional),
│                         x_proseg (optional), y_proseg (optional)
├── Shapes
│     ├── 'nucleus_boundaries_vendor'  (optional)   cell_id_vendor, cell_id_proseg
│     ├── 'cell_boundaries_vendor'     (recommended)
│     └── 'cell_boundaries_proseg'     (recommended)
└── Tables
      ├── 'table_vendor'   → cell_boundaries_vendor
      └── 'table_proseg'   → cell_boundaries_proseg
```

## Implementation

- `spatialdata-io` draft PR (LuisHeinzlmeier/spatialdata-io#1):
  - `add_segmentation(sdata, method, path)` and `read_proseg`;
  - adds `cell_id_<method>`, `cell_boundaries_<method>` and `table_<method>`.
- Planned:
  - readers for Baysor, Segger and Cellpose;
  - `validate(sdata)` for ID links and counts vs `cell_id`.

## Discussion

Open questions:

1. Should the instrument's segmentation be renamed (`vendor`), or keep generic names?
2. 3D results: keep only 2D outlines, or also per-z polygons? Some tools segment per z-layer: Proseg can output a separate polygon per cell and z-layer (`--output-cell-polygon-layers`; see Figure 2 of the SegTraQ preprint), Baysor writes per-layer polygons for 3D runs (`cell_boundaries_3d.parquet`), and Cellpose returns 3D label volumes (`do_3D`). SpatialData can store 3D labels, but shapes are 2D only, so per-layer outlines would need e.g. one shapes element per layer or a `z` column.
3. Overlapping cells: shapes can overlap, labels cannot (one cell per pixel). How should overlaps be stored in labels, e.g. one label layer per overlap level or a separate overlap mask?
4. Pixel and vector outlines: some methods output masks, others polygons. When both are stored, they should agree under SpatialData's pixel convention (pixel `[i, j]` covers `[j, j+1) × [i, i+1)`). `to_polygons()` currently breaks this ([scverse/spatialdata#1301](https://github.com/scverse/spatialdata/issues/1301)); `validate()` should check it.
5. Where the readers live, and who maintains them: in `spatialdata-io`, in their own package, or in the segmentation tools themselves. Readers must follow every new release of a tool. To reduce this burden, a new release could trigger an agent that adapts the reader in a pull request, merged automatically if tests on the tool's example outputs pass; such readers would be marked as automatically maintained, without guarantee.
6. Extension to bin-based platforms.

We are looking for feedback and encourage it. Created with ❤️ for all spatial omics practitioners.

## References

- Xenium Ranger import-segmentation: https://www.10xgenomics.com/support/software/xenium-ranger/latest/analysis/XR-import-segmentation
- Proseg: https://github.com/dcjones/proseg
- Baysor: https://kharchenkolab.github.io/Baysor/
- Cellpose outputs: https://cellpose.readthedocs.io/en/latest/outputs.html
- Segger: https://www.biorxiv.org/content/10.1101/2025.03.14.643160
- SegTraQ preprint (Lazic et al.): https://www.biorxiv.org/content/10.64898/2026.12.08.772380v1
- Cellpose 3D: https://cellpose.readthedocs.io/en/latest/do3d.html
- Baysor outputs: https://kharchenkolab.github.io/Baysor/latest/outputs/
- sopa: https://gustaveroussy.github.io/sopa/
- SegTraQ issue #195: https://github.com/LazDaria/SegTraQ/issues/195
- spoQC: https://github.com/heylf/spoQC
- SpatialData tables: https://spatialdata.scverse.org/en/stable/tutorials/notebooks/notebooks/examples/tables.html
