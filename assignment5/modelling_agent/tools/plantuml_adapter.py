# -*- coding: utf-8 -*-
"""PlantUML adapter — generate use-case and class diagrams via plantuml.jar."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def _esc(name: str) -> str:
    return name.replace(" ", "_")


def build_usecase_puml(payload: dict) -> str:
    lines = [
        "@startuml",
        "left to right direction",
        "skinparam packageStyle rectangle",
        "skinparam actorStyle awesome",
        f'title {payload.get("project", "System")} — Use Case Diagram',
        "",
    ]
    actors = sorted(
        {
            a
            for uc in payload.get("use_cases_hints", [])
            for a in uc.get("actors", ["Stakeholder"])
        }
    )
    for actor in actors:
        lines.append(f'actor "{actor}" as {_esc(actor)}')
    lines.append('rectangle "Artifact Traceability System" {')
    for uc in payload.get("use_cases_hints", []):
        uname = uc["name"]
        lines.append(f'  usecase "{uname}" as {_esc(uname)}')
    lines.append("}")
    for uc in payload.get("use_cases_hints", []):
        uname = uc["name"]
        for actor in uc.get("actors", ["Stakeholder"]):
            lines.append(f"{_esc(actor)} --> {_esc(uname)}")
    lines.append("@enduml")
    return "\n".join(lines)


def build_class_puml(payload: dict) -> str:
    lines = [
        "@startuml",
        "skinparam classAttributeIconSize 0",
        "skinparam linetype ortho",
        f'title {payload.get("project", "System")} — Class Diagram',
        "",
    ]
    for enum in payload.get("enumerations", []):
        lines.append(f'enum {enum["name"]} {{')
        for lit in enum.get("literals", []):
            lines.append(f"  {lit}")
        lines.append("}")
        lines.append("")

    for cls in payload.get("classes", []):
        keyword = "abstract class" if cls.get("kind") == "abstract" else "class"
        lines.append(f'{keyword} {cls["name"]} {{')
        for attr in cls.get("attributes", []):
            lines.append(f'  - {attr["name"]} : {attr["type"]}')
        for op in cls.get("operations", []):
            lines.append(
                f'  + {op["name"]}({op.get("params", "")}) : {op.get("returns", "void")}'
            )
        lines.append("}")
        lines.append("")

    for cls in payload.get("classes", []):
        for parent in cls.get("superclasses", []):
            lines.append(f'{parent} <|-- {cls["name"]}')
        for assoc in cls.get("associations", []):
            target = assoc["target"]
            # skip enum association drawn as attribute where possible; still show type links
            sm = assoc.get("source_mult", "*")
            tm = assoc.get("target_mult", "*")
            label = assoc.get("name", "")
            lines.append(
                f'{cls["name"]} "{sm}" --> "{tm}" {target} : {label}'
            )

    lines.append("@enduml")
    return "\n".join(lines)


def render_plantuml(puml_path: Path, jar: Path, out_dir: Path) -> Path:
    if not jar.exists():
        raise FileNotFoundError(f"PlantUML jar not found: {jar}")
    java = shutil.which("java")
    if not java:
        raise RuntimeError("Java runtime not found on PATH")
    cmd = [
        java,
        "-jar",
        str(jar),
        "-tpng",
        "-charset",
        "UTF-8",
        "-o",
        str(out_dir.resolve()),
        str(puml_path.resolve()),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"PlantUML failed ({proc.returncode}): {proc.stderr or proc.stdout}"
        )
    png = out_dir / (puml_path.stem + ".png")
    if not png.exists():
        # plantuml may write next to source depending on version
        alt = puml_path.with_suffix(".png")
        if alt.exists():
            target = out_dir / alt.name
            if alt.resolve() != target.resolve():
                shutil.move(str(alt), str(target))
            png = target
    if not png.exists():
        raise FileNotFoundError(f"Expected PNG not produced for {puml_path}")
    return png
