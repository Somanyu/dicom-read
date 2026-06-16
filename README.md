# DICOM Reader

Python scripts to read and extract metadata from DICOM files into plain text output.

---

## What is DICOM?

**DICOM** (Digital Imaging and Communications in Medicine) is the international standard for medical imaging files. Every image you see on a hospital monitor — X-ray, MRI, CT, ultrasound — is stored and transmitted as a DICOM file.

A DICOM file is not just an image. It is a container that holds:

- **Patient information** — name, ID, age, sex
- **Study information** — date, modality, institution, equipment
- **Image data** — the actual pixels (or frames for cine/video)
- **Metadata tags** — hundreds of structured data elements, each identified by a `(group, element)` tag like `(0028,0010)` for Rows

### Normal DICOM (Image / Cine)

A standard image DICOM holds one or more pixel frames:

- **Single image** — one frame, `NumberOfFrames = 1` (e.g. a chest X-ray, one ultrasound still)
- **Cine / multi-frame** — multiple frames in one file, `NumberOfFrames > 1` (e.g. a cardiac ultrasound clip, fluoroscopy run)

Key tags in image DICOMs:

| Tag           | Name             | Example                |
| ------------- | ---------------- | ---------------------- |
| `(0008,0060)` | Modality         | US, MR, CT, CR         |
| `(0028,0010)` | Rows             | 970                    |
| `(0028,0011)` | Columns          | 1552                   |
| `(0028,0008)` | Number of Frames | 1 (image) or >1 (cine) |
| `(0028,0100)` | Bits Allocated   | 8 or 16                |
| `(7FE0,0010)` | Pixel Data       | raw image bytes        |

---

### SR DICOM (Structured Report)

An SR DICOM contains **no pixel data**. Instead it holds a structured clinical document — findings, measurements, assessments, and coded conclusions — organised as a tree called the **Content Tree**.

Each node in the tree is a **content item** with:

- **ValueType** — what kind of data it holds: `TEXT`, `NUM`, `CODE`, `CONTAINER`, `DATE`, `PNAME`, etc.
- **ConceptNameCodeSequence** — the medical concept being described (e.g. "Long Axis", "Assessment Category")
- **RelationshipType** — how it connects to its parent node

#### Relationship types explained

| Relationship      | Meaning                                                |
| ----------------- | ------------------------------------------------------ |
| `CONTAINS`        | Parent section holds this as a child item              |
| `HAS CONCEPT MOD` | Qualifies or narrows the parent (e.g. adds laterality) |
| `HAS OBS CONTEXT` | Background context — who/when/where, not a finding     |
| `HAS PROPERTIES`  | An attribute or measurement belonging to the parent    |

#### SR Templates (TID)

Every SR follows a standardised **Template ID (TID)** defined in DICOM PS3.16. The template dictates which nodes are required, what codes are allowed, and how they must relate.

| TID   | Template                           | Specialty                       |
| ----- | ---------------------------------- | ------------------------------- |
| 1500  | Measurement Report                 | General quantitative imaging    |
| 4200  | Breast Imaging Report              | Breast MRI / mammography        |
| 5000  | Ultrasound Procedure Report        | General ultrasound              |
| 5100  | OB-GYN Ultrasound Procedure Report | Fetal biometry, gestational age |
| 10001 | Radiation Dose Report              | Dose tracking                   |

---

## Project Structure

```
dicom-read/
├── read_dicom.py       # For image and cine DICOM files
├── read_sr_dicom.py    # For SR (Structured Report) DICOM files
├── requirements.txt
└── README.md
```

---

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## Usage

### Read an image or cine DICOM

```bash
source venv/bin/activate
python3 read_dicom.py path/to/file.dcm
```

Output is saved as `path/to/file.txt` by default. To specify a custom output path:

```bash
python3 read_dicom.py path/to/file.dcm -o output.txt
```

To process an entire folder of DICOM files:

```bash
for f in path/to/folder/*.dcm; do python3 read_dicom.py "$f"; done
```

**Output sections:**

- `FILE META INFORMATION` — transfer syntax, SOP class
- `DICOM METADATA` — all tags with tag ID, name, VR, and value
- `IMAGE / CINE SUMMARY` — dimensions, frame count, bits, pixel data size, frame rate (cine)

---

### Read an SR DICOM

```bash
source venv/bin/activate
python3 read_sr_dicom.py path/to/sr_file.dcm
```

Output is saved as `path/to/sr_file.txt` by default. To specify a custom output path:

```bash
python3 read_sr_dicom.py path/to/sr_file.dcm -o output.txt
```

**Output sections:**

- `FILE META INFORMATION` — transfer syntax, SOP class
- `SR METADATA` — all header tags
- `SR SUMMARY` — SR type, document title, completion/verification flags, patient info
- `SR CONTENT TREE` — the full report tree, indented by depth, showing relationship types, concept names, values, and value types

---

## Sample Datasets

### Image / Cine DICOM

| Source                                                                                 | Modality         | Notes                                                |
| -------------------------------------------------------------------------------------- | ---------------- | ---------------------------------------------------- |
| [DICOM Library](https://www.dicomlibrary.com)                                          | Various          | Free, no login, anonymized samples                   |
| [OsiriX Sample Datasets](https://www.osirix-viewer.com/resources/dicom-image-library/) | CT, MRI, US      | Includes multi-frame cine cardiac datasets           |
| [saga-it.com](https://saga-it.com/dicom/samples)                                       | US, CT, MR, CR   | Filter by modality, direct download                  |
| [The Cancer Imaging Archive (TCIA)](https://www.cancerimagingarchive.net)              | CT, MRI, PET, US | Free, registration required, use NBIA Data Retriever |

> **Note:** TCIA files download as `.tcia` manifest files. You need the **NBIA Data Retriever** app (available on the TCIA website) to download the actual `.dcm` files.

### SR DICOM

| Source                                                                                                 | Collection    | Notes                                                  |
| ------------------------------------------------------------------------------------------------------ | ------------- | ------------------------------------------------------ |
| [TCIA — Breast-MRI-NACT-Pilot](https://www.cancerimagingarchive.net/collection/breast-mri-nact-pilot/) | Breast MRI SR | Comprehensive SR, TID 4200, includes pathology results |
| [TCIA — LIDC-IDRI](https://www.cancerimagingarchive.net/collection/lidc-idri/)                         | Lung CT SR    | Nodule annotation SR files                             |

### OB/GYN Specific

Public OB/GYN DICOM datasets are limited due to patient privacy. The closest available:

| Source                                       | Notes                                                                                                     |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| [Radiopaedia](https://radiopaedia.org)       | Free account required. Search "obstetric ultrasound" or "fetal ultrasound". Download via the case viewer. |
| [TCIA](https://www.cancerimagingarchive.net) | TCGA-OV (ovarian), TCGA-UCEC (uterine), TCGA-CESC (cervical) — CT/MRI, not ultrasound                     |
