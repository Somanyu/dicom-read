import sys
import argparse
from pathlib import Path

import pydicom
from pydicom.sequence import Sequence

SR_SOP_CLASSES = {
    "1.2.840.10008.5.1.4.1.1.88.11": "Basic Text SR",
    "1.2.840.10008.5.1.4.1.1.88.22": "Enhanced SR",
    "1.2.840.10008.5.1.4.1.1.88.33": "Comprehensive SR",
    "1.2.840.10008.5.1.4.1.1.88.34": "Comprehensive 3D SR",
    "1.2.840.10008.5.1.4.1.1.88.35": "Extensible SR",
    "1.2.840.10008.5.1.4.1.1.88.50": "Key Object Selection Document",
    "1.2.840.10008.5.1.4.1.1.88.59": "Mammography CAD SR",
    "1.2.840.10008.5.1.4.1.1.88.65": "Chest CAD SR",
    "1.2.840.10008.5.1.4.1.1.88.67": "X-Ray Radiation Dose SR",
    "1.2.840.10008.5.1.4.1.1.88.69": "Colon CAD SR",
    "1.2.840.10008.5.1.4.1.1.88.72": "Simplified Adult Echo SR",
    "1.2.840.10008.5.1.4.1.1.88.73": "Patient Radiation Dose SR",
}


def safe_str(value) -> str:
    if isinstance(value, (bytes, bytearray)):
        if len(value) > 64:
            return f"<binary data, {len(value)} bytes>"
        for enc in ("utf-8", "latin-1"):
            try:
                decoded = value.decode(enc)
                if decoded.isprintable():
                    return decoded
            except UnicodeDecodeError:
                pass
        return value.hex()
    raw = str(value)
    return "".join(c if (c.isprintable() and ord(c) < 128) else f"\\x{ord(c):02x}" for c in raw)


def get_code_meaning(seq) -> str:
    """Extract human-readable CodeMeaning from a code sequence."""
    if not seq:
        return ""
    item = seq[0]
    meaning = safe_str(getattr(item, "CodeMeaning", ""))
    value = safe_str(getattr(item, "CodeValue", ""))
    scheme = safe_str(getattr(item, "CodingSchemeDesignator", ""))
    if meaning:
        return f"{meaning} ({scheme}:{value})" if value else meaning
    return value


def get_numeric_value(measured_value_seq) -> str:
    """Extract value + unit from a MeasuredValueSequence."""
    if not measured_value_seq:
        return ""
    item = measured_value_seq[0]
    num = safe_str(getattr(item, "NumericValue", ""))
    unit_seq = getattr(item, "MeasurementUnitsCodeSequence", None)
    unit = get_code_meaning(unit_seq) if unit_seq else ""
    return f"{num} {unit}".strip()


def format_content_item(item, depth=0) -> list:
    """Recursively format one SR content item and its children."""
    indent = "  " * depth
    lines = []

    value_type = safe_str(getattr(item, "ValueType", "UNKNOWN"))
    relationship = safe_str(getattr(item, "RelationshipType", ""))
    concept_seq = getattr(item, "ConceptNameCodeSequence", None)
    concept = get_code_meaning(concept_seq) if concept_seq else ""

    # ── Resolve the value based on ValueType ──────────────────────────────────
    if value_type == "TEXT":
        value = safe_str(getattr(item, "TextValue", ""))
    elif value_type == "NUM":
        mv_seq = getattr(item, "MeasuredValueSequence", None)
        value = get_numeric_value(mv_seq) if mv_seq else ""
    elif value_type == "CODE":
        code_seq = getattr(item, "ConceptCodeSequence", None)
        value = get_code_meaning(code_seq) if code_seq else ""
    elif value_type == "DATETIME":
        value = safe_str(getattr(item, "DateTime", ""))
    elif value_type == "DATE":
        value = safe_str(getattr(item, "Date", ""))
    elif value_type == "TIME":
        value = safe_str(getattr(item, "Time", ""))
    elif value_type == "PNAME":
        value = safe_str(getattr(item, "PersonName", ""))
    elif value_type == "UIDREF":
        value = safe_str(getattr(item, "UID", ""))
    elif value_type == "IMAGE":
        ref_seq = getattr(item, "ReferencedSOPSequence", None)
        if ref_seq:
            ref = ref_seq[0]
            value = f"SOP Instance: {safe_str(getattr(ref, 'ReferencedSOPInstanceUID', ''))}"
        else:
            value = "<image reference>"
    elif value_type == "CONTAINER":
        value = ""
    else:
        value = f"<{value_type}>"

    # ── Format the line ────────────────────────────────────────────────────────
    rel_tag = f"[{relationship}] " if relationship else ""
    if value_type == "CONTAINER":
        lines.append(f"{indent}{rel_tag}CONTAINER: {concept}")
    else:
        lines.append(f"{indent}{rel_tag}{concept}: {value}  [{value_type}]")

    # ── Recurse into children ──────────────────────────────────────────────────
    child_seq = getattr(item, "ContentSequence", None)
    if child_seq:
        for child in child_seq:
            lines.extend(format_content_item(child, depth + 1))

    return lines


def format_element(elem, indent=0):
    prefix = "  " * indent
    tag = f"({elem.tag.group:04X},{elem.tag.element:04X})"
    name = elem.name or "Unknown"
    vr = elem.VR

    if vr == "SQ":
        header = f"{prefix}{tag}  {name}  [SQ]"
        if not elem.value:
            return header
        nested_lines = []
        for i, ds_item in enumerate(elem.value):
            nested_lines.append(f"{prefix}  Item {i + 1}:")
            for child in ds_item:
                nested_lines.append(format_element(child, indent + 2))
        return header + "\n" + "\n".join(nested_lines)
    if vr in ("OB", "OW", "OD", "OF", "OL", "OV", "UN"):
        size = len(elem.value) if isinstance(elem.value, (bytes, bytearray)) else "?"
        return f"{prefix}{tag}  {name}  [{vr}]  <{size} bytes>"
    return f"{prefix}{tag}  {name}  [{vr}]  {safe_str(elem.value)}"


def describe_sr(ds: pydicom.Dataset) -> list:
    lines = []

    # ── File meta ──────────────────────────────────────────────────────────────
    if hasattr(ds, "file_meta") and ds.file_meta:
        lines.append("=" * 70)
        lines.append("FILE META INFORMATION")
        lines.append("=" * 70)
        for elem in ds.file_meta:
            lines.append(format_element(elem))
        lines.append("")

    # ── SR header metadata ─────────────────────────────────────────────────────
    lines.append("=" * 70)
    lines.append("SR METADATA")
    lines.append("=" * 70)

    CONTENT_SEQ_TAG = pydicom.tag.Tag(0x0040, 0xA730)
    for elem in ds:
        if elem.tag == CONTENT_SEQ_TAG:
            continue  # printed separately below
        lines.append(format_element(elem))

    # ── SR summary ────────────────────────────────────────────────────────────
    lines.append("")
    lines.append("=" * 70)
    lines.append("SR SUMMARY")
    lines.append("=" * 70)

    sop_uid = safe_str(getattr(ds, "SOPClassUID", "Unknown"))
    sr_type = SR_SOP_CLASSES.get(sop_uid, "Unknown SR type")
    modality = safe_str(getattr(ds, "Modality", "Unknown"))
    completion = safe_str(getattr(ds, "CompletionFlag", ""))
    verification = safe_str(getattr(ds, "VerificationFlag", ""))
    study_date = safe_str(getattr(ds, "StudyDate", ""))
    patient = safe_str(getattr(ds, "PatientName", ""))
    patient_id = safe_str(getattr(ds, "PatientID", ""))

    doc_title_seq = getattr(ds, "ConceptNameCodeSequence", None)
    doc_title = get_code_meaning(doc_title_seq) if doc_title_seq else ""

    lines.append(f"  SR Type           : {sr_type}")
    lines.append(f"  SOP Class UID     : {sop_uid}")
    lines.append(f"  Modality          : {modality}")
    lines.append(f"  Document Title    : {doc_title}")
    lines.append(f"  Completion Flag   : {completion}")
    lines.append(f"  Verification Flag : {verification}")
    lines.append(f"  Study Date        : {study_date}")
    lines.append(f"  Patient Name      : {patient}")
    lines.append(f"  Patient ID        : {patient_id}")
    lines.append("")

    # ── SR content tree ────────────────────────────────────────────────────────
    lines.append("=" * 70)
    lines.append("SR CONTENT TREE")
    lines.append("=" * 70)

    content_seq = getattr(ds, "ContentSequence", None)
    if content_seq:
        # Root-level concept
        root_concept_seq = getattr(ds, "ConceptNameCodeSequence", None)
        root_concept = get_code_meaning(root_concept_seq) if root_concept_seq else "Root"
        lines.append(f"CONTAINER: {root_concept}")
        for item in content_seq:
            lines.extend(format_content_item(item, depth=1))
    else:
        lines.append("  <No ContentSequence found in this SR>")

    lines.append("")
    return lines


def main():
    parser = argparse.ArgumentParser(
        description="Read a DICOM SR file and write its structured content to a text file."
    )
    parser.add_argument("dicom_file", help="Path to the DICOM SR file")
    parser.add_argument(
        "-o", "--output",
        help="Output text file path (default: <dicom_file>.txt)",
    )
    args = parser.parse_args()

    dicom_path = Path(args.dicom_file)
    if not dicom_path.exists():
        print(f"Error: file not found: {dicom_path}", file=sys.stderr)
        sys.exit(1)

    output_path = Path(args.output) if args.output else dicom_path.with_suffix(".txt")

    print(f"Reading SR DICOM file: {dicom_path}")
    ds = pydicom.dcmread(str(dicom_path), force=True)

    modality = safe_str(getattr(ds, "Modality", ""))
    sop_uid = safe_str(getattr(ds, "SOPClassUID", ""))
    if modality != "SR" and not sop_uid.startswith("1.2.840.10008.5.1.4.1.1.88"):
        print(f"Warning: this file may not be an SR (Modality={modality}, SOP={sop_uid})")

    lines = describe_sr(ds)
    output_path.write_text("\n".join(lines), encoding="utf-8", errors="replace")
    print(f"Output written to : {output_path}")
    print(f"Total lines       : {len(lines)}")


if __name__ == "__main__":
    main()
