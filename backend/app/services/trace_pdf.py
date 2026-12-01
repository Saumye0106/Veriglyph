"""A readable PDF of one label version's trace and audit trail (PRD FR-22). The JSON export is the machine copy."""
from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_SS = getSampleStyleSheet()
_CELL = _SS["BodyText"].clone("cell", fontSize=7.5, leading=9.5)
_H = _SS["Heading2"]


def _p(text: Any) -> Paragraph:
    return Paragraph(escape(str(text if text is not None else "")), _CELL)


def _table(rows: list[list[Any]], widths: list[float]) -> Table:
    # splitInRow: a value taller than a page splits across pages instead of failing the export
    t = Table([[_p(c) for c in r] for r in rows], colWidths=widths, repeatRows=1, splitInRow=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#999999")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def _source(s: dict[str, Any]) -> str:
    if s["type"] == "product_field":
        return f"{s['name']} = {s['value']} ({s['system']} {s['record']})"
    if s["type"] == "rule":
        return f"{s['name']} v{s['version']}: {s['citation'] or 'no citation'}"
    return f"{s['name']} v{s['version']} [{s['status']}]"


def render(export: dict[str, Any]) -> bytes:
    t, trail = export["trace"], export["trail"]
    v, buf = t["version"], io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=f"Trace for label version {v['id']}")
    w = landscape(A4)[0] - 24 * mm
    out: list[Any] = [Paragraph("Label version trace and audit trail", _SS["Title"])]
    ch, ck, cm = t["change"], t["check"], t["completeness"]
    facts = [
        ["Version", f"{v['id']} (v{v['version_no']}, {v['state']})"],
        ["Market / language", f"{v['market']} / {v['language']}"],
        ["Author", v["author"]],
        ["Change", "none" if not ch else f"{ch['type']} {ch['source_record_id']} ({ch['source_system']})"],
        ["Check", "not checked" if not ck else f"rule base {ck['rule_base_hash'][:16]}"],
        ["Trace completeness", f"{cm['with_source']} of {cm['elements']} elements have a source"],
        ["Audit chain", f"verified through {export['chain_verified_events']} events"]]
    out += [_table(facts, [40 * mm, w - 40 * mm]), Spacer(1, 6 * mm), Paragraph("Elements", _H)]
    rows = [["Element", "Value", "Source", "Findings"]]
    for e in t["elements"]:
        src = "\n".join(_source(x) for x in e["sources"]) or "none"
        found = "\n".join(f"{f['severity']}: {f['message']}" for f in e["findings"]) or "none"
        rows.append([e["element_key"] + (f" ({e['locale']})" if e["locale"] else ""), e["value"], src, found])
    out.append(_table(rows, [45 * mm, 60 * mm, w - 175 * mm, 70 * mm]))
    if t["review"]:
        out += [Spacer(1, 6 * mm), Paragraph("Review and decisions", _H)]
        d = [["Reviewer", "Outcome", "Signature meaning", "Comment", "When"]] + [
            [x["reviewer"], x["outcome"], x["meaning"], x["comment"], x["decided_at"]]
            for x in t["review"]["decisions"]]
        out.append(_table(d, [40 * mm, 25 * mm, 60 * mm, w - 175 * mm, 50 * mm]))
        if t["review"]["release"]:
            rel = t["review"]["release"]
            out.append(_p(f"Release package {rel['id']}, content hash {rel['content_hash']}"))
    out += [Spacer(1, 6 * mm), Paragraph("Audit trail for this version", _H)]
    rows = [["When", "Action", "Object", "Reason", "Hash"]] + [
        [e["occurred_at"], e["action"], f"{e['object_type']} {str(e['object_id'])[:8]}", e["reason"] or "",
         e["hash"][:16]] for e in trail]
    out.append(_table(rows, [45 * mm, 45 * mm, 50 * mm, w - 175 * mm, 35 * mm]))
    doc.build(out)
    return buf.getvalue()
