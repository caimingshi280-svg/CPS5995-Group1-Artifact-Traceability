# -*- coding: utf-8 -*-
"""Export a simplified UML 2 XMI file for Papyrus/UML tool import compatibility."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape


def export_xmi(payload: dict, out_path: Path) -> Path:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<xmi:XMI xmlns:uml="http://www.eclipse.org/uml2/5.0.0/UML" '
        'xmlns:xmi="http://www.omg.org/spec/XMI/20131001" xmi:version="2.1">',
        f'  <uml:Model xmi:id="_model1" name="{escape(payload.get("project", "Model"))}">',
    ]
    for enum in payload.get("enumerations", []):
        eid = f'enum_{enum["name"]}'
        lines.append(f'    <packagedElement xmi:type="uml:Enumeration" xmi:id="{eid}" name="{enum["name"]}">')
        for i, lit in enumerate(enum.get("literals", [])):
            lines.append(
                f'      <ownedLiteral xmi:type="uml:EnumerationLiteral" '
                f'xmi:id="{eid}_L{i}" name="{escape(lit)}"/>'
            )
        lines.append("    </packagedElement>")

    for cls in payload.get("classes", []):
        cid = f'class_{cls["name"]}'
        is_abs = "true" if cls.get("kind") == "abstract" else "false"
        lines.append(
            f'    <packagedElement xmi:type="uml:Class" xmi:id="{cid}" '
            f'name="{cls["name"]}" isAbstract="{is_abs}">'
        )
        for i, attr in enumerate(cls.get("attributes", [])):
            lines.append(
                f'      <ownedAttribute xmi:type="uml:Property" xmi:id="{cid}_A{i}" '
                f'name="{escape(attr["name"])}">'
                f'<type xmi:type="uml:PrimitiveType" href="pathmap://UML_LIBRARIES/'
                f'UMLPrimitiveTypes.library.uml#{escape(attr["type"])}"/>'
                f"</ownedAttribute>"
            )
        for i, op in enumerate(cls.get("operations", [])):
            lines.append(
                f'      <ownedOperation xmi:type="uml:Operation" xmi:id="{cid}_O{i}" '
                f'name="{escape(op["name"])}"/>'
            )
        lines.append("    </packagedElement>")

    # Generalizations
    gi = 0
    for cls in payload.get("classes", []):
        for parent in cls.get("superclasses", []):
            lines.append(
                f'    <packagedElement xmi:type="uml:Generalization" xmi:id="gen_{gi}" '
                f'general="class_{parent}" specific="class_{cls["name"]}"/>'
            )
            gi += 1

    # Use cases as packaged elements (simplified)
    for i, uc in enumerate(payload.get("use_cases_hints", [])):
        lines.append(
            f'    <packagedElement xmi:type="uml:UseCase" xmi:id="uc_{i}" '
            f'name="{escape(uc["name"])}"/>'
        )
    lines.append(
        '    <packagedElement xmi:type="uml:Actor" xmi:id="actor_Stakeholder" name="Stakeholder"/>'
    )

    lines.append("  </uml:Model>")
    lines.append("</xmi:XMI>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
