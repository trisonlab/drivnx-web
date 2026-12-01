"""Workbooks written by hand with `zipfile`, never by DrivnX or the reader it uses, so a test's expected values
come from the XML it wrote."""

import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RELATIONSHIPS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_RELATIONSHIPS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml"
# A header `id` above the number 1, in each worksheet not given its own content.
ONE_ROW = (
    "<sheetData>"
    '<row r="1"><c r="A1" t="inlineStr"><is><t>id</t></is></c></row>'
    '<row r="2"><c r="A2"><v>1</v></c></row>'
    "</sheetData>"
)


def _styles(formats: Sequence[int | tuple[int, str]]) -> str:
    """Cell style 0 is General, and style n is `formats[n - 1]`: a built-in format's id, or a custom one's
    `(id, code)`."""
    custom, styles = [], ['<xf numFmtId="0"/>']
    for chosen in formats:
        if isinstance(chosen, tuple):
            number, code = chosen
            custom.append(f'<numFmt numFmtId="{number}" formatCode={quoteattr(code)}/>')
        else:
            number = chosen
        styles.append(f'<xf numFmtId="{number}" applyNumberFormat="1"/>')
    return (
        f'<styleSheet xmlns="{MAIN}"><numFmts count="{len(custom)}">{"".join(custom)}</numFmts>'
        f'<cellXfs count="{len(styles)}">{"".join(styles)}</cellXfs></styleSheet>'
    )


def workbook(
    path: Path,
    sheets: list[tuple[str, str, str | None]],
    *,
    content: Mapping[str, str] | None = None,
    formats: Sequence[int | tuple[int, str]] | None = None,
    strings: Sequence[str] | None = None,
    date1904: bool = False,
) -> Path:
    """A workbook of these sheets, each `(name, "worksheet" or "chartsheet", state)`, where state is None, "hidden"
    or "veryHidden".

    `content` gives a worksheet, by name, what goes inside its `<worksheet>` element, such as `<dimension>` and
    `<sheetData>`; any other worksheet holds `ONE_ROW`. `formats` adds `xl/styles.xml` (see `_styles`), `strings`
    adds `xl/sharedStrings.xml`, and `date1904` marks the workbook as counting dates from 1904.
    """
    content = content or {}
    overrides, entries, relationships, parts = [], [], [], {}
    for number, (name, kind, state) in enumerate(sheets, start=1):
        part = f"{kind}s/sheet{number}.xml"
        overrides.append(
            f'<Override PartName="/xl/{part}" ContentType="{CONTENT_TYPE}.{kind}+xml"/>'
        )
        shown = f' state="{state}"' if state else ""
        entries.append(f'<sheet name="{name}" sheetId="{number}"{shown} r:id="rId{number}"/>')
        relationships.append(
            f'<Relationship Id="rId{number}" Type="{RELATIONSHIPS}/{kind}" Target="{part}"/>'
        )
        if kind == "worksheet":
            parts[f"xl/{part}"] = (
                f'<worksheet xmlns="{MAIN}">{content.get(name, ONE_ROW)}</worksheet>'
            )
        else:
            parts[f"xl/{part}"] = (
                f'<chartsheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"/>'
                "</sheetViews></chartsheet>"
            )
    extra = {}
    if formats is not None:
        extra["styles"] = ("styles.xml", _styles(formats))
    if strings is not None:
        items = "".join(f"<si><t>{escape(text)}</t></si>" for text in strings)
        extra["sharedStrings"] = (
            "sharedStrings.xml",
            f'<sst xmlns="{MAIN}" count="{len(strings)}" uniqueCount="{len(strings)}">{items}</sst>',
        )
    for number, (kind, (part, xml)) in enumerate(extra.items(), start=len(sheets) + 1):
        overrides.append(
            f'<Override PartName="/xl/{part}" ContentType="{CONTENT_TYPE}.{kind}+xml"/>'
        )
        relationships.append(
            f'<Relationship Id="rId{number}" Type="{RELATIONSHIPS}/{kind}" Target="{part}"/>'
        )
        parts[f"xl/{part}"] = xml
    properties = '<workbookPr date1904="1"/>' if date1904 else ""
    parts = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{CONTENT_TYPE}.sheet.main+xml"/>'
            f"{''.join(overrides)}</Types>"
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{PACKAGE_RELATIONSHIPS}">'
            f'<Relationship Id="rId1" Type="{RELATIONSHIPS}/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            f'<workbook xmlns="{MAIN}" xmlns:r="{RELATIONSHIPS}">{properties}'
            f"<sheets>{''.join(entries)}</sheets></workbook>"
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{PACKAGE_RELATIONSHIPS}">{"".join(relationships)}</Relationships>'
        ),
        **parts,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, part_xml in parts.items():
            archive.writestr(name, part_xml)
    return path
