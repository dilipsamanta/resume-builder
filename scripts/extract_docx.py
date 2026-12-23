"""Read all the text of a Word resume, in reading order, without changing it.

    extract_docx.py RESUME.docx --out FILE.json [--copy-to DIR [--replace]]

Reads headers, body paragraphs, tables, text boxes, hyperlinks and footers. The
text goes to FILE.json as numbered blocks; only a summary without resume text is
printed. --copy-to also stores a byte-for-byte copy of the resume.
"""

import argparse
import io
import json
import re
import zipfile
from pathlib import Path

import docx
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml.ns import qn

from _common import ScriptError, read_bytes, run_main, sha256, write_bytes

MAX_UNPACKED = 300 * 1024 * 1024
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
ALTERNATE, CHOICE, FALLBACK = MC + "AlternateContent", MC + "Choice", MC + "Fallback"
BLIP = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
W_VAL, R_ID = qn("w:val"), qn("r:id")
P, TBL, TXBX = qn("w:p"), qn("w:tbl"), qn("w:txbxContent")
PROPERTIES = {qn("w:pPr"), qn("w:rPr"), qn("w:sdtPr"), qn("w:sdtEndPr")}
DELETED = {qn("w:del"), qn("w:moveFrom")}
CHARACTERS = {qn("w:tab"): "\t", qn("w:br"): "\n", qn("w:cr"): "\n", qn("w:noBreakHyphen"): "-"}
FIELD_LINK = re.compile(r'HYPERLINK\s+"([^"]+)"')


def is_on(properties, name):
    """True/False for a Word on/off property, or None if it is not set."""
    element = properties.find(qn(name)) if properties is not None else None
    if element is None:
        return None
    return element.get(W_VAL, "true") not in ("0", "false", "off", "none")


class Styles:
    def __init__(self, document):
        self.by_id = {s.get(qn("w:styleId")): s for s in document.styles.element.findall(qn("w:style"))}

    def chain(self, style_id):
        seen = set()
        while style_id in self.by_id and style_id not in seen:
            seen.add(style_id)
            style = self.by_id[style_id]
            yield style
            based_on = style.find(qn("w:basedOn"))
            style_id = based_on.get(W_VAL) if based_on is not None else None

    def name(self, style_id):
        style = self.by_id.get(style_id)
        name = style.find(qn("w:name")) if style is not None else None
        return name.get(W_VAL) if name is not None else ""

    def flag(self, style_id, name):
        for style in self.chain(style_id):
            value = is_on(style.find(qn("w:rPr")), name)
            if value is not None:
                return value
        return None

    def is_list(self, style_id):
        return any(s.find(qn("w:pPr") + "/" + qn("w:numPr")) is not None for s in self.chain(style_id))


class Reader:
    def __init__(self, document):
        self.styles = Styles(document)
        self.blocks = []
        self.elements = []  # the paragraph behind each block, for edit_skills.py
        self.hidden = self.tracked = False

    def read_container(self, node, part, where, inside=()):
        """Read paragraphs and tables, looking through content controls and similar wrappers."""
        table_number = 0
        for child in self.unwrapped(node, {P, TBL}):
            if child.tag == P:
                self.read_paragraph(child, part, where, inside)
                continue
            table_number += 1
            for r, row in enumerate(self.unwrapped(child, {qn("w:tr")}), 1):
                for c, cell in enumerate(self.unwrapped(row, {qn("w:tc")}), 1):
                    label = f"table {table_number}, row {r}, column {c}"
                    self.read_container(cell, part, where, inside + (label,))

    def unwrapped(self, node, wanted):
        for child in node:
            if child.tag in wanted:
                yield child
            elif child.tag in DELETED:
                self.tracked = True
            elif isinstance(child.tag, str) and child.tag not in PROPERTIES:
                yield from self.unwrapped(child, wanted)

    def read_paragraph(self, paragraph, part, where, inside):
        properties = paragraph.find(qn("w:pPr"))
        style = properties.find(qn("w:pStyle")) if properties is not None else None
        style_id = style.get(W_VAL) if style is not None else None

        pieces, links, boxes = [], [], []  # pieces are (text, bold)
        self.walk(paragraph, part, style_id, pieces, links, boxes)
        text = "".join(piece for piece, _ in pieces)
        if text.strip():
            block = {"id": len(self.blocks) + 1, "where": ", ".join((where,) + inside), "text": text}
            name = self.styles.name(style_id)
            if name and name.lower() != "normal":
                block["style"] = name
            if (properties is not None and properties.find(qn("w:numPr")) is not None) or self.styles.is_list(style_id):
                block["list"] = True
            solid = [(piece, bold) for piece, bold in pieces if piece.strip()]
            if all(bold for _, bold in solid):
                block["bold"] = True
            elif solid[0][1]:
                lead = ""
                for piece, bold in pieces:
                    if piece.strip() and not bold:
                        break
                    lead += piece
                block["bold_start"] = lead.strip()
            if links:
                block["links"] = links
            self.blocks.append(block)
            self.elements.append(paragraph)
        for box in boxes:
            self.read_container(box, part, where, inside + ("text box",))

    def walk(self, node, part, style_id, pieces, links, boxes):
        for child in node:
            tag = child.tag
            if not isinstance(tag, str) or tag in PROPERTIES:
                continue
            if tag in DELETED:
                self.tracked = True
            elif tag == TXBX:
                boxes.append(child)
            elif tag == ALTERNATE:
                # The same text box is stored twice, for new and old versions of Word.
                options = child.findall(CHOICE) + child.findall(FALLBACK)
                with_box = [o for o in options if next(o.iter(TXBX), None) is not None]
                for option in (with_box or options)[:1]:
                    self.walk(option, part, style_id, pieces, links, boxes)
            elif tag == qn("w:r"):
                self.read_run(child, part, style_id, pieces, links, boxes)
            elif tag in (qn("w:hyperlink"), qn("w:fldSimple")):
                inner = []
                self.walk(child, part, style_id, inner, links, boxes)
                pieces.extend(inner)
                self.add_link(child, part, "".join(text for text, _ in inner), links)
            else:
                self.tracked = self.tracked or tag == qn("w:ins")
                self.walk(child, part, style_id, pieces, links, boxes)

    def read_run(self, run, part, style_id, pieces, links, boxes):
        properties = run.find(qn("w:rPr"))
        run_style = properties.find(qn("w:rStyle")) if properties is not None else None
        run_style = run_style.get(W_VAL) if run_style is not None else None

        def flag(name):
            for value in (is_on(properties, name), self.styles.flag(run_style, name), self.styles.flag(style_id, name)):
                if value is not None:
                    return value
            return False

        hidden, bold, text = flag("w:vanish"), flag("w:b"), ""
        for child in run:
            if child.tag == qn("w:t"):
                text += child.text or ""
            elif child.tag in CHARACTERS:
                text += CHARACTERS[child.tag]
            elif child.tag == qn("w:instrText"):
                links.extend({"text": "", "url": url} for url in FIELD_LINK.findall(child.text or ""))
            elif isinstance(child.tag, str) and child.tag not in PROPERTIES and not hidden:
                self.walk([child], part, style_id, pieces, links, boxes)
        if hidden:
            self.hidden = self.hidden or bool(text.strip())
        elif text:
            pieces.append((text, bold))

    @staticmethod
    def add_link(element, part, text, links):
        if element.tag == qn("w:fldSimple"):
            links.extend({"text": text, "url": url} for url in FIELD_LINK.findall(element.get(qn("w:instr"), "")))
            return
        relation = part.rels.get(element.get(R_ID))
        if relation is not None and relation.is_external:
            links.append({"text": text, "url": relation.target_ref})


def open_document(data):
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise ScriptError(
            "This file is password-protected or in the old .doc format. In Word, remove any "
            "password, or use Save As to save it as Word Document (.docx)."
        )
    problem = ScriptError(
        "This is not a readable .docx file. Open it in Word and use Save As, Word Document (.docx), then try again."
    )
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            if sum(item.file_size for item in package.infolist()) > MAX_UNPACKED:
                raise ScriptError("This file is far larger than a resume should be, so it was not opened.")
        return docx.Document(io.BytesIO(data))
    except ScriptError:
        raise
    except Exception:
        raise problem from None


def read_document(document, body=None):
    """Return (reader, warnings). The reader holds the blocks and their paragraphs."""
    reader = Reader(document)
    main = document.part
    body = document.element.body if body is None else body

    # Only headers and footers that a section uses; a file can hold unused ones.
    def read_edges(tag, rel_type, label):
        done = set()
        for reference in body.iter(qn(tag)):
            relation = main.rels.get(reference.get(R_ID))
            if relation is None or relation.reltype != rel_type or relation.target_part.partname in done:
                continue
            done.add(relation.target_part.partname)
            reader.read_container(relation.target_part.element, relation.target_part, label)

    read_edges("w:headerReference", RT.HEADER, "header")
    reader.read_container(body, main, "body")
    read_edges("w:footerReference", RT.FOOTER, "footer")

    warnings = []
    if reader.hidden:
        warnings.append("The resume has hidden text. It was left out.")
    if reader.tracked:
        warnings.append("The resume has tracked changes. They were read as if accepted.")
    pictures = sum(1 for _ in body.iter(BLIP))
    if pictures:
        warnings.append(f"The resume has {pictures} picture(s). Any words inside a picture cannot be read.")
    return reader, warnings


def store_copy(source, data, folder, replace):
    target = Path(folder) / source.name
    if target.exists():
        if target.samefile(source) or read_bytes(target, "saved copy of the resume") == data:
            return target
        if not replace:
            raise ScriptError(
                "A different resume with this name is already saved in the resume folder. Ask the user "
                "whether to replace the saved copy, then run again with --replace."
            )
    write_bytes(target, data, "copy of the resume")
    return target


def main():
    parser = argparse.ArgumentParser(description="Read the text of a Word resume.")
    parser.add_argument("resume", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="where to save the extracted text (JSON)")
    parser.add_argument("--copy-to", type=Path, help="folder that receives an exact copy of the resume")
    parser.add_argument("--replace", action="store_true", help="replace a different copy of the same name")
    args = parser.parse_args()

    if args.resume.suffix.lower() != ".docx":
        raise ScriptError("Only .docx files are supported. Open the resume in Word and save it as Word Document (.docx).")
    if args.out.exists() and args.resume.exists() and args.out.samefile(args.resume):
        raise ScriptError("The output file must not be the resume itself.")

    data = read_bytes(args.resume, "resume")
    reader, warnings = read_document(open_document(data))
    blocks = reader.blocks
    if not blocks:
        raise ScriptError("No text was found in this resume. It may be a scan or picture, which cannot be read.")
    if (args.resume.parent / ("~$" + args.resume.name[2:])).exists():
        warnings.append("The resume seems to be open in Word. Unsaved changes were not read.")

    copy = store_copy(args.resume, data, args.copy_to, args.replace) if args.copy_to else None
    digest = sha256(data)
    # One block per line keeps the file easy to read in parts.
    lines = ",\n".join("  " + json.dumps(block, ensure_ascii=False) for block in blocks)
    text = '{"sha256": "%s",\n "warnings": %s,\n "blocks": [\n%s\n]}\n' % (
        digest, json.dumps(warnings, ensure_ascii=False), lines)
    write_bytes(args.out, text.encode("utf-8"), "extracted text")
    return {
        "ok": True,
        "sha256": digest,
        "copy": copy.as_posix() if copy else None,
        "text_file": args.out.as_posix(),
        "block_count": len(blocks),
        "warnings": warnings,
    }


if __name__ == "__main__":
    run_main(main)
