# -*- coding: utf-8 -*-
"""PlantUML sources for the HLD and LLD diagrams, rendered through plantuml.jar."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from design_agent.naming import snake

STYLE = ["skinparam defaultFontName Arial", "skinparam shadowing false", "skinparam dpi 110"]


def _alias(name: str) -> str:
    return "".join(ch for ch in name.title() if ch.isalnum())


def component_diagram(hld: dict, project: str) -> str:
    L = ["@startuml", *STYLE, "skinparam componentStyle uml2", f"title {project} — Component Diagram (HLD)", ""]
    L += ['package "Presentation" {', '  [Web UI] as UI', '  [REST API] as API', "}"]
    L.append('package "Application" {')
    for c in hld["components"]:
        a = _alias(c["name"])
        L.append(f'  component "{c["name"]}" as {a}')
        L.append(f'  interface "{c["interface"]}" as I{a}')
        L.append(f"  {a} -up- I{a}")
    L.append("}")
    L += ['package "Domain" {', f'  [Shared Domain Kernel\\n{len(hld["shared_kernel"]["classes"])} value class(es), '
          f'{len(hld["shared_kernel"]["enumerations"])} enumerations] as Kernel', "}"]
    L += ['package "Infrastructure" {', "  [Repositories] as Repo", '  database "PostgreSQL" as DB', "}"]
    L += ["UI --> API : HTTPS / JSON"]
    for c in hld["components"]:
        a = _alias(c["name"])
        L.append(f"API ..> I{a}")
        L.append(f"{a} ..> Kernel")
        if c["tables"]:
            L.append(f"{a} ..> Repo")
    iface = {c["name"]: c["interface"] for c in hld["components"]}
    for d in hld["dependencies"]:
        L.append(f'{_alias(d["from"])} ..> I{_alias(d["to"])} : <<use>> {iface[d["to"]]}')
    L += ["Repo --> DB : SQL", "@enduml"]
    return "\n".join(L)


def ui_diagram(screens: list[dict], project: str) -> str:
    """Navigation map of the user-interface screens (one per modelled use case)."""
    L = ["@startuml", *STYLE, "left to right direction",
         f"title {project} — User Interface Map",
         "skinparam rectangle {", "  roundCorner 8", "}", ""]
    L.append('rectangle "Main navigation\\n(authenticated Stakeholder)" as Nav')
    groups: dict[str, list[dict]] = {}
    for s in screens:
        if s["kind"] == "shell":
            continue
        groups.setdefault(s["component"], []).append(s)
    for comp, items in groups.items():
        a = _alias(comp)
        L.append(f'package "{comp}" {{')
        for i, s in enumerate(items):
            sid = f"{a}_{i}"
            L.append(f'  rectangle "{s["screen"]}\\n{s["endpoint"]}" as {sid}')
            L.append(f"  Nav --> {sid}")
        L.append("}")
    L.append("@enduml")
    return "\n".join(L)


def deployment_diagram(hld: dict, project: str) -> str:
    L = ["@startuml", *STYLE, f"title {project} — Deployment Diagram (HLD)", ""]
    aliases = {}
    for i, n in enumerate(hld["deployment"]):
        a = f"N{i}"
        aliases[n["node"]] = a
        kind = "cloud" if "External" in n["node"] else "node"
        L.append(f'{kind} "{n["node"]}" as {a} {{')
        for j, h in enumerate(n["hosts"]):
            shape = "database" if "PostgreSQL" in h else "artifact"
            L.append(f'  {shape} "{h}" as {a}_{j}')
        L.append("}")
    L += ['N0 --> N1 : HTTPS (JSON REST)', 'N1 --> N2 : TCP 5432 (SQL)', 'N1 ..> N3 : resolves locationURI (read-only)', "@enduml"]
    return "\n".join(L)


def design_class_diagram(lld: dict, project: str) -> str:
    L = ["@startuml", *STYLE, "skinparam classAttributeIconSize 0", "left to right direction",
         f"title {project} — Service and Repository Design (LLD)", ""]
    for s in lld["services"]:
        L.append(f'class {s["name"]} <<service>> {{')
        for op in s["operations"]:
            args = ", ".join(p["name"] for p in op["params"] if p["name"] != "actor_id")
            L.append(f'  + {op["name"]}({args}) : {op["returns"]}')
        L.append("}")
    for r in lld["repositories"]:
        L.append(f'interface {r["name"]} <<repository>> {{')
        for m in r["methods"]:
            L.append(f"  + {m}")
        L.append("}")
    seen = set()
    for s in lld["services"]:
        for op in s["operations"]:
            for _, target, _ in op["steps"]:
                if target.endswith(("Repository", "Service")) and target != s["name"] and (s["name"], target) not in seen:
                    seen.add((s["name"], target))
                    L.append(f"{s['name']} ..> {target}")
    L.append("@enduml")
    return "\n".join(L)


def sequence_diagram(lld: dict, op_name: str, project: str) -> str:
    services = {s["name"]: s for s in lld["services"]}
    svc = next(s for s in lld["services"] if any(o["name"] == op_name for o in s["operations"]))
    op = next(o for o in svc["operations"] if o["name"] == op_name)
    ep = next((e for e in lld["api"] if e["operation"] == f"{svc['name']}.{op_name}"), None)
    branch_err = next((e for e in op["errors"] if "Violation" in e or "Referenced" in e), None)
    http = {e["name"]: e["http"] for e in lld["errors"]}

    participants = []
    for _, target, msg in op["steps"]:
        participants.append(target)
        inner = next((o for o in services.get(target, {}).get("operations", []) if o["name"] == msg.split("(")[0]), None)
        participants += [t for _, t, _ in (inner["steps"] if inner else [])]
    L = ["@startuml", *STYLE, "autonumber", f"title {project} — Sequence: {op['use_case']} ({op_name})", "",
         "actor Stakeholder", 'participant "REST API" as API', f"participant {svc['name']}"]
    L += [f"participant {p}" for p in dict.fromkeys(participants) if p != svc["name"]]
    args = ", ".join(p["name"] for p in op["params"])
    L.append(f"Stakeholder -> API : {ep['method']} {ep['path']}" if ep else "Stakeholder -> API : request")
    L.append(f"API -> {svc['name']} : {op_name}({args})")

    opened = False
    for _, target, msg in op["steps"]:
        L.append(f"{svc['name']} -> {target} : {msg}")
        inner = next((o for o in services.get(target, {}).get("operations", []) if o["name"] == msg.split("(")[0]), None)
        for _, t2, m2 in (inner["steps"] if inner else []):
            L.append(f"{target} -> {t2} : {m2}")
            L.append(f"{t2} --> {target}")
        L.append(f"{target} --> {svc['name']}" + (f" : {inner['returns']}" if inner else ""))
        if branch_err and not opened and (inner or msg.startswith("is_")):
            cond = "result.valid is false" if "Violation" in branch_err else "record is referenced"
            L += [f"alt {cond}", f"  {svc['name']} --> API : {branch_err}",
                  f"  API --> Stakeholder : {http[branch_err]}", "else otherwise"]
            opened = True
    L.append(f"{svc['name']} --> API : {op['returns']}")
    L.append(f"API --> Stakeholder : {ep['success'] if ep else 200}")
    if opened:
        L.append("end")
    others = [f"{e} ({http[e]})" for e in op["errors"] if e != branch_err]
    if others:
        L.append(f"note over API : Other failures: {', '.join(others)}")
    L.append("@enduml")
    return "\n".join(L)


def state_diagram(sm: dict, project: str, create_op: str, update_op: str) -> str:
    L = ["@startuml", *STYLE, f"title {project} — {sm['enum']} State Machine (LLD)", "",
         f"[*] --> {sm['initial']} : {create_op}"]
    for t in sm["transitions"]:
        L.append(f"{t['from']} --> {t['to']} : {update_op}")
    for t in sm["terminal"]:
        L.append(f"{t} --> [*]")
    note = sm["note"].replace("; ", ";\\n")
    L.append(f"note right of {sm['terminal'][0] if sm['terminal'] else sm['initial']} : {note}")
    L.append("@enduml")
    return "\n".join(L)


def render(puml_path: Path, jar: Path) -> Path:
    java = shutil.which("java")
    if not java or not jar.exists():
        raise RuntimeError("Java and plantuml.jar are required to render design diagrams")
    proc = subprocess.run(
        [java, "-DPLANTUML_LIMIT_SIZE=16384", "-jar", str(jar), "-tpng", "-charset", "UTF-8",
         "-o", str(puml_path.parent.resolve()), str(puml_path.resolve())],
        capture_output=True, text=True,
    )
    png = puml_path.with_suffix(".png")
    if proc.returncode != 0 or not png.exists():
        raise RuntimeError(f"PlantUML failed for {puml_path.name}: {proc.stderr or proc.stdout}")
    return png


def domain_class_diagram(lld: dict, project: str) -> str:
    """Class diagram with use-case operations on their owning classes (Part B)."""
    L = ["@startuml", *STYLE, "skinparam classAttributeIconSize 0",
         "hide empty members", "left to right direction",
         f"title {project} — Domain Classes with Use-Case Operations", ""]
    for c in lld["domain"]:
        stereo = "abstract" if c.get("abstract") else "class"
        L.append(f'class {c["name"]} <<{stereo}>> {{')
        for a in c["attributes"]:
            L.append(f'  - {a["py_name"]} : {a["type"]}')
        for op in c["operations"]:
            args = ", ".join(p["name"] for p in op.get("params_refined") or [])
            ret = op.get("returns") or "bool"
            L.append(f'  + {snake(op["name"])}({args}) : {ret}')
        L.append("}")
        if c.get("parent"):
            L.append(f'{c["parent"]} <|-- {c["name"]}')
    L.append("@enduml")
    return "\n".join(L)


def write_all(hld: dict, lld: dict, project: str, out_dir: Path, jar: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sources = {
        "hld_component": component_diagram(hld, project),
        "hld_deployment": deployment_diagram(hld, project),
        "lld_service_design": design_class_diagram(lld, project),
        "lld_domain_classes": domain_class_diagram(lld, project),
        "ui_map": ui_diagram(lld.get("user_interfaces", []), project),
    }
    for op in ("create_traceability_link", "create_artifact_version", "delete_artifact"):
        if any(o["name"] == op for s in lld["services"] for o in s["operations"]):
            sources[f"lld_sequence_{op}"] = sequence_diagram(lld, op, project)
    sm = lld["state_machine"]
    if sm:
        sources[f"lld_state_{snake(sm['enum'])}"] = state_diagram(sm, project, "create_traceability_link", "update_trace_status")
    pngs = {}
    for name, src in sources.items():
        p = out_dir / f"{name}.puml"
        p.write_text(src, encoding="utf-8")
        pngs[name] = render(p, jar)
    return pngs
