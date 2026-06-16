import sys
import argparse
from pathlib import Path

import pydicom
from pydicom.sequence import Sequence


def safe_str(value) -> str:
    """Convert any value to a clean, printable ASCII-safe string."""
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
    # Escape any non-printable / non-ASCII characters that slipped through
    return "".join(c if (c.isprintable() and ord(c) < 128) else f"\\x{ord(c):02x}" for c in raw)


def format_value(value, indent=0):
    """Recursively format a DICOM element value as a readable string."""
    prefix = "  " * indent
    if isinstance(value, Sequence):
        lines = []
        for i, dataset in enumerate(value):
            lines.append(f"{prefix}  Item {i + 1}:")
            for elem in dataset:
                lines.append(format_element(elem, indent + 2))
        return "\n".join(lines)
    return safe_str(value)


def format_element(elem, indent=0):
    """Format a single DICOM DataElement."""
    prefix = "  " * indent
    tag = f"({elem.tag.group:04X},{elem.tag.element:04X})"
    name = elem.name or "Unknown"
    vr = elem.VR

    if vr == "SQ":
        header = f"{prefix}{tag}  {name}  [SQ]"
        value_str = format_value(elem.value, indent)
        return f"{header}\n{value_str}" if value_str else header
    if vr in ("OB", "OW", "OD", "OF", "OL", "OV", "UN"):
        size = len(elem.value) if isinstance(elem.value, (bytes, bytearray)) else "?"
        return f"{prefix}{tag}  {name}  [{vr}]  <{size} bytes>"
    return f"{prefix}{tag}  {name}  [{vr}]  {format_value(elem.value, indent)}"


def describe_dicom(ds: pydicom.Dataset) -> list[str]:
    """Build a list of text lines describing the DICOM dataset."""
    lines = []

    # ── File meta ──────────────────────────────────────────────────────────────
    if hasattr(ds, "file_meta") and ds.file_meta:
        lines.append("=" * 70)
        lines.append("FILE META INFORMATION")
        lines.append("=" * 70)
        for elem in ds.file_meta:
            lines.append(format_element(elem))
        lines.append("")

    # ── Core identification ────────────────────────────────────────────────────
    lines.append("=" * 70)
    lines.append("DICOM METADATA")
    lines.append("=" * 70)

    for elem in ds:
        if elem.tag == pydicom.tag.Tag(0x7FE0, 0x0010):
            continue  # skip raw pixel data — handled separately below
        lines.append(format_element(elem))

    # ── Image / cine summary ───────────────────────────────────────────────────
    lines.append("")
    lines.append("=" * 70)
    lines.append("IMAGE / CINE SUMMARY")
    lines.append("=" * 70)

    rows = getattr(ds, "Rows", None)
    cols = getattr(ds, "Columns", None)
    n_frames = getattr(ds, "NumberOfFrames", None)
    modality = getattr(ds, "Modality", "Unknown")
    sop_class = getattr(ds, "SOPClassUID", "Unknown")
    transfer_syntax = getattr(ds, "file_meta", None)
    ts_uid = (
        str(transfer_syntax.TransferSyntaxUID)
        if transfer_syntax and hasattr(transfer_syntax, "TransferSyntaxUID")
        else "Unknown"
    )

    file_type = "Cine (multi-frame)" if (n_frames and int(n_frames) > 1) else "Single image"

    lines.append(f"  File type         : {file_type}")
    lines.append(f"  Modality          : {modality}")
    lines.append(f"  SOP Class UID     : {sop_class}")
    lines.append(f"  Transfer Syntax   : {ts_uid}")
    lines.append(f"  Dimensions        : {rows} rows x {cols} columns")
    lines.append(f"  Number of frames  : {n_frames if n_frames is not None else 1}")

    bits_alloc = getattr(ds, "BitsAllocated", None)
    bits_stored = getattr(ds, "BitsStored", None)
    samples = getattr(ds, "SamplesPerPixel", None)
    photometric = getattr(ds, "PhotometricInterpretation", None)

    lines.append(f"  Bits allocated    : {bits_alloc}")
    lines.append(f"  Bits stored       : {bits_stored}")
    lines.append(f"  Samples per pixel : {samples}")
    lines.append(f"  Photometric interp: {photometric}")

    # Frame rate for cine
    frame_time = getattr(ds, "FrameTime", None)
    frame_rate = getattr(ds, "CineRate", getattr(ds, "RecommendedDisplayFrameRate", None))
    if frame_time:
        lines.append(f"  Frame time (ms)   : {frame_time}")
    if frame_rate:
        lines.append(f"  Frame rate (fps)  : {frame_rate}")

    # Pixel data presence
    has_pixel = hasattr(ds, "PixelData")
    pixel_size = len(ds.PixelData) if has_pixel else 0
    lines.append(f"  Pixel data present: {has_pixel}  ({pixel_size:,} bytes)")

    lines.append("")
    return lines


def main():
    parser = argparse.ArgumentParser(
        description="Read a DICOM file and write its metadata to a text file."
    )
    parser.add_argument("dicom_file", help="Path to the DICOM file")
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

    print(f"Reading DICOM file: {dicom_path}")
    ds = pydicom.dcmread(str(dicom_path), force=True)

    lines = describe_dicom(ds)

    output_path.write_text("\n".join(lines), encoding="utf-8", errors="replace")
    print(f"Output written to : {output_path}")
    print(f"Total lines       : {len(lines)}")


if __name__ == "__main__":
    main()
