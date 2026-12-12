# -*- coding: utf-8 -*-
"""Low-level design: service operations, repositories, O/R mapping, REST API, state machine."""
from __future__ import annotations

import re

from design_agent import analysis as A
from design_agent.naming import mentions, pascal, resource, singular, snake

PRIMITIVES = {"String": "str", "Integer": "int", "Boolean": "bool"}

ERROR_CATALOG = {
    "AuthorizationError": (403, "The actor is not an authorized Stakeholder for this operation."),
    "NotFoundError": (404, "A referenced record does not exist."),
    "DuplicateIdError": (409, "An identifier or unique field is already in use (NFR-01)."),
    "ReferencedEntityError": (409, "The record is still referenced and cannot be deleted (FR-16)."),
    "InvalidEnumValueError": (422, "A value is outside a closed enumeration (NFR-04)."),
    "InvalidTimestampError": (422, "A StructuredTimestamp component is out of range (FR-14)."),
    "InvalidValueError": (422, "A value is outside its permitted set."),
    "LinkRuleViolationError": (422, "No TraceabilityRule permits the proposed link (FR-07)."),
    "InvalidTransitionError": (422, "The requested TraceStatus change is not allowed."),
    "ImmutableFieldError": (422, "The field cannot be changed after creation."),
}


class Ctx:
    def __init__(self, req_msg, model_msg, hld):
        self.requirements = req_msg["requirements"]
        self.req_text = {r["id"]: r["text"] for r in self.requirements}
        self.cm = model_msg["class_model"]
        self.classes = {c["name"]: c for c in self.cm["classes"]}
        self.enums = {e["name"]: e for e in self.cm["enumerations"]}
        self.assocs = self.cm["associations"]
        self.children = {}
        for g in self.cm["generalizations"]:
            self.children.setdefault(g["parent"], []).append(g["child"])
        self.parent = {g["child"]: g["parent"] for g in self.cm["generalizations"]}
        an = hld["_analysis"]
        self.uc_comp, self.owner, self.table_map = an["uc_comp"], an["owner"], an["table_map"]
        self.initial = A.initial_values(self.requirements)
        self.value_sets = A.value_sets(self.requirements)
        self.ranges = A.range_constraints(self.requirements)
        self.relationships = list(model_msg["erd_model"]["relationships"])
        self.entities = {e["name"]: e for e in model_msg["erd_model"]["entities"]}

    def referencing_tables(self, cls: str) -> list[str]:
        """Tables whose FK would block deleting cls (subtype rows cascade, so they are excluded)."""
        family = {cls} | set(self.children.get(cls, []))
        own = {t for t, i in self.table_map.items() if i["class"] in family and i["kind"] in ("entity", "subtype")}
        return sorted({r["child"] for r in self.relationships
                       if r["parent"] in own and r["child"] not in own and r.get("on_delete") != "CASCADE"})

    def table_of(self, cls: str, kind: str = "entity") -> str | None:
        return next((t for t, i in self.table_map.items() if i["class"] == cls and i["kind"] == kind), None)

    def pk_of(self, table: str) -> str:
        return next(c["name"] for c in self.entities[table]["columns"] if c.get("pk"))

    def text(self, frs):
        return " ".join(self.req_text.get(f, "") for f in frs)

    def py_type(self, uml: str) -> str:
        if uml.endswith("[]"):
            return f"list[{self.py_type(uml[:-2])}]"
        return PRIMITIVES.get(uml, uml)

    def all_attrs(self, cls):
        chain = []
        while cls:
            chain = self.classes[cls]["attributes"] + chain
            cls = self.parent.get(cls)
        return chain

    def id_attr(self, cls):
        for a in self.all_attrs(cls):
            if a["name"].endswith("Id"):
                return a["name"]
        return None


def _p(name, type_, optional=False, note=""):
    return {"name": name, "type": type_, "optional": optional, "note": note}


def _service_name(component: str) -> str:
    return pascal(component.split("&")[0].replace("Management", "").replace("Engine", "").strip()) + "Service"


def _attr_type(ctx, cls, attr):
    if attr["name"] in ctx.value_sets:
        return pascal(attr["name"])
    return ctx.py_type(attr["type"])


def _create_params(ctx: Ctx, cls: str, frs: list[str]):
    text = ctx.text(frs)
    params, refs = [], []
    for a in ctx.assocs:
        if a["target"] == cls and a.get("source_mult") == "1" and a.get("target_mult") == "*":
            params.append(_p(f"{snake(a['source'])}_id", "str", note=f"owning {a['source']}"))
            refs.append(a["source"])
        m = re.match(r"(\w+)Of$", a["name"])
        if a["target"] == cls and m:
            params.append(_p(f"{m.group(1)}_{snake(a['source'])}_id", "str", note=f"{m.group(1)} {a['source']}"))
            refs.append(a["source"])
    for attr in ctx.all_attrs(cls):
        if attr["type"] in ctx.initial:
            continue
        optional = re.search(rf"optional {attr['name']}\b", text) is not None
        params.append(_p(snake(attr["name"]), _attr_type(ctx, cls, attr), optional))
    for a in ctx.assocs:
        if a["source"] != cls:
            continue
        if a["target"] in ctx.enums and a.get("target_mult") == "1":
            params.append(_p(snake(a["target"]), a["target"]))
        elif a["target"] in ctx.enums:
            params.append(_p(snake(a["name"]), f"list[{a['target']}]"))
        elif a.get("target_mult") == "1" and a["target"] in ctx.classes:
            if ctx.id_attr(a["target"]):
                params.append(_p(f"{snake(a['name'])}_{snake(a['target'])}_id", "str"))
                refs.append(a["target"])
            else:
                params.append(_p(snake(a["name"]), a["target"]))
    if ctx.children.get(cls):
        params.append(_p("subtype_attributes", "dict[str, str]", True,
                         "type-specific fields, see subtype mapping"))
    return params, refs


def _repo(ctx: Ctx, cls: str) -> str:
    while cls in ctx.parent:
        cls = ctx.parent[cls]
    return f"{cls}Repository"


def _errors_for(params, refs, extra=()):
    errs = ["AuthorizationError"]
    if refs:
        errs.append("NotFoundError")
    if any(p["type"] in ("StructuredTimestamp",) for p in params):
        errs.append("InvalidTimestampError")
    errs.extend(extra)
    return list(dict.fromkeys(errs))


def _enum_error(ctx, params):
    return any(p["type"] in ctx.enums or any(e in p["type"] for e in ctx.enums) for p in params)


def _mutable_fields(ctx, cls, text):
    segment = re.split(r"\bshall not\b", text)[0]
    idx = segment.lower().rfind("update")
    segment = segment[idx:] if idx >= 0 else ""
    fields = [a for a in ctx.all_attrs(cls) if mentions(segment, a["name"]) and a["name"] != ctx.id_attr(cls)]
    immutable = [a["name"] for a in ctx.all_attrs(cls) if mentions(text.split("shall not")[-1], a["name"])] if "shall not" in text else []
    for e in ctx.enums:
        if "shall not" in text and mentions(text.split("shall not")[-1], e):
            immutable.append(e)
    return fields, immutable


def derive_operations(ctx: Ctx, uc: dict, all_ucs: list[dict]) -> list[dict]:
    name, frs = uc["name"], uc["related_fr"]
    verb = A.verb_of(name)
    targets = A.main_classes(name, list(ctx.classes.values()))
    cls = targets[-1] if targets else None
    owning = cls
    if verb == "validate":
        owning = next(
            (c for c, rec in ctx.classes.items()
             if any(o.get("name") == "isLinkValid" for o in rec.get("operations") or [])),
            cls,
        ) or cls
    text = ctx.text(frs)
    actor = _p("actor_id", "str", note="authenticated Stakeholder")
    base = {"use_case": name, "requirements": frs, "preconditions": [], "postconditions": [], "steps": []}
    ops = []

    if verb in ("register", "create", "attach", "configure"):
        params, refs = _create_params(ctx, cls, frs)
        extra = ["DuplicateIdError"]
        if _enum_error(ctx, params):
            extra.append("InvalidEnumValueError")
        if any(p["type"] in {pascal(v) for v in ctx.value_sets} for p in params):
            extra.append("InvalidValueError")
        steps = [("Service", "AccessControl", "authorize(actor_id)")]
        for r in dict.fromkeys(refs):
            for pname in [p["name"] for p in params if p["name"].endswith(f"{snake(r)}_id")]:
                steps.append(("Service", _repo(ctx, r), f"get({pname})"))
        validate = next((u for u in all_ucs if u["name"] == "Validate " + name.split(" ", 1)[1]), None)
        if validate and verb == "create":
            extra.append("LinkRuleViolationError")
            steps.append(("Service", _service_name(ctx.uc_comp[validate["name"]]),
                          "validate_traceability_link(source, target, kind)"))
            base["preconditions"].append(f"{validate['name']} returns valid ({', '.join(validate['related_fr'])})")
        steps.append(("Service", _repo(ctx, cls), "add(entity)"))
        post = [f"A new {cls} is stored with a unique {ctx.id_attr(cls) or 'id'}."]
        for enum, lit in ctx.initial.items():
            if any(a["type"] == enum for a in ctx.all_attrs(cls)):
                post.append(f"{enum} is set to {lit}.")
        ops.append({**base, "name": snake(name), "params": [actor] + params, "returns": cls,
                    "errors": _errors_for(params, refs, extra), "steps": steps, "postconditions": post,
                    "preconditions": base["preconditions"] + [f"Referenced {r} records exist." for r in dict.fromkeys(refs)]})

    elif verb == "manage":
        params, refs = _create_params(ctx, cls, frs)
        if re.search(r"\bcreate\b", text):
            ops.append({**base, "name": f"create_{snake(cls)}", "params": [actor] + params, "returns": cls,
                        "errors": _errors_for(params, refs, ["DuplicateIdError"]),
                        "steps": [("Service", "AccessControl", "authorize(actor_id)"),
                                  ("Service", _repo(ctx, cls), "add(entity)")],
                        "postconditions": [f"A new {cls} is stored."]})
        if re.search(r"\bupdate", text):
            fields, immutable = _mutable_fields(ctx, cls, text)
            ops.append({**base, "name": f"update_{snake(cls)}",
                        "params": [actor, _p(snake(ctx.id_attr(cls)), "str")] +
                                  [_p(snake(a["name"]), _attr_type(ctx, cls, a), True) for a in fields],
                        "returns": cls, "errors": ["AuthorizationError", "NotFoundError", "DuplicateIdError"],
                        "steps": [("Service", "AccessControl", "authorize(actor_id)"),
                                  ("Service", _repo(ctx, cls), "get(id)"), ("Service", _repo(ctx, cls), "update(entity)")],
                        "postconditions": [f"Only {', '.join(a['name'] for a in fields)} may change."]})

    elif verb == "update":
        fields, immutable = _mutable_fields(ctx, cls, text)
        if not fields:
            fields = [a for a in ctx.all_attrs(cls) if singular(a["name"]) in [singular(t.lower()) for t in name.split()]]
        params = [actor, _p(snake(ctx.id_attr(cls)), "str")]
        errors = ["AuthorizationError", "NotFoundError"]
        status_field = next((a for a in fields if a["type"] in ctx.initial), None)
        if status_field:
            params.append(_p(snake(status_field["name"]), status_field["type"]))
            params.append(_p("change_note", "str", True, "stored with the previous status"))
            errors += ["InvalidEnumValueError", "InvalidTransitionError"]
        else:
            params += [_p(snake(a["name"]), _attr_type(ctx, cls, a), True) for a in fields]
            if immutable:
                errors.append("ImmutableFieldError")
        post = [f"Fields not listed ({', '.join(immutable)}) are unchanged."] if immutable else []
        if status_field:
            post = [f"{status_field['type']} changes only along permitted transitions; previous value and actor are recorded."]
        ops.append({**base, "name": snake(name), "params": params, "returns": cls, "errors": errors,
                    "steps": [("Service", "AccessControl", "authorize(actor_id)"),
                              ("Service", _repo(ctx, cls), "get(id)"),
                              ("Service", _repo(ctx, cls), "update(entity)")],
                    "postconditions": post})

    elif verb == "validate":
        params, _ = _create_params(ctx, cls, frs)
        objs = [p for p in params if p["name"].endswith("_id") and p["note"] and p["note"] != "authenticated Stakeholder"]
        sig = [_p(p["name"].rsplit("_", 2)[0], p["note"].split()[-1]) for p in objs]
        sig += [p for p in params if p["type"] in ctx.enums and p["type"] not in ctx.initial]
        ops.append({**base, "name": snake(name), "params": sig, "returns": "ValidationResult",
                    "errors": [], "steps": [("Service", "TraceabilityRuleRepository", "list_all()")],
                    "postconditions": ["valid is True only if at least one rule permits the kind for both artifact types."]})

    elif verb == "query":
        params = []
        for e in ctx.enums:
            if mentions(text, e) and any(a["target"] == e for a in ctx.assocs if a["source"] == cls):
                params.append(_p(snake(e), e, True))
        if "keyword" in text:
            params.append(_p("keyword", "str", True, "matches id or name"))
        ops.append({**base, "name": snake(name), "params": params, "returns": f"list[{cls}Impact]",
                    "errors": ["InvalidEnumValueError"],
                    "steps": [("Service", _repo(ctx, cls), "search(filters)"),
                              ("Service", "TraceabilityLinkRepository", "find_by_artifact(artifact_id)")],
                    "postconditions": ["Each result lists links where the artifact is the source or the target."]})

    elif verb == "set":
        field = next(a for a in ctx.all_attrs(cls) if singular(a["name"]) in [t.lower() for t in name.split()])
        ops.append({**base, "name": snake(name),
                    "params": [actor, _p(snake(ctx.id_attr(cls)) if ctx.id_attr(cls) else f"{snake(cls)}_id", "str"),
                               _p(snake(field["name"]), _attr_type(ctx, cls, field))],
                    "returns": cls, "errors": ["AuthorizationError", "NotFoundError", "InvalidValueError"],
                    "steps": [("Service", _repo(ctx, cls), "get(id)"), ("Service", _repo(ctx, cls), "update(entity)")],
                    "postconditions": [f"{field['name']} is one of {ctx.value_sets.get(field['name'], [])}."]})

    elif verb == "associate":
        left, right = targets[0], targets[-1]
        ops.append({**base, "name": snake(name),
                    "params": [actor, _p(f"{snake(left)}_id", "str"), _p(f"{snake(right)}_ids", "list[str]")],
                    "returns": "None", "errors": ["AuthorizationError", "NotFoundError"],
                    "steps": [("Service", _repo(ctx, right), "get(id) for each id"),
                              ("Service", _repo(ctx, left), "add_association(...)")],
                    "postconditions": [f"Each {right} is linked to the {left} once."]})
        if "removed" in text:
            ops.append({**base, "name": f"remove_{snake(left)}_{snake(right)}",
                        "params": [actor, _p(f"{snake(left)}_id", "str"), _p(f"{snake(right)}_id", "str")],
                        "returns": "None", "errors": ["AuthorizationError", "NotFoundError"],
                        "steps": [("Service", _repo(ctx, left), "remove_association(...)")],
                        "postconditions": ["The association row is removed."]})
    for op in ops:
        op["owning_class"] = owning if verb != "associate" else (targets[0] if targets else owning)
    return ops


def delete_operations(ctx: Ctx) -> dict[str, list[dict]]:
    """Delete operations for classes named in a 'reject deletion of ...' requirement."""
    out: dict[str, list[dict]] = {}
    for r in ctx.requirements:
        m = re.search(r"reject deletion of (.+?) that is still referenced by (.+?)\.", r["text"])
        if not m:
            continue
        for cls in ctx.classes:
            if not mentions(m.group(1), cls):
                continue
            comp = ctx.owner[cls]
            referrers = ctx.referencing_tables(cls)
            out.setdefault(comp, []).append({
                "name": f"delete_{snake(cls)}", "use_case": "(cross-cutting) referential integrity",
                "requirements": [r["id"]], "owning_class": cls,
                "params": [_p("actor_id", "str"), _p(snake(ctx.id_attr(cls)), "str")], "returns": "None",
                "errors": ["AuthorizationError", "NotFoundError", "ReferencedEntityError"],
                "preconditions": [f"No row in {', '.join(referrers)} references the {cls}."],
                "postconditions": [f"The {cls} row (and its subtype row, if any) is removed."],
                "steps": [("Service", "AccessControl", "authorize(actor_id)"),
                          ("Service", _repo(ctx, cls), "get(id)"),
                          ("Service", _repo(ctx, cls), "is_referenced(id)"),
                          ("Service", _repo(ctx, cls), "delete(id)")],
            })
    return out


def build_repositories(ctx: Ctx, services: list[dict]) -> list[dict]:
    repos = []
    for cls, comp in ctx.owner.items():
        if comp == A.SHARED or not ctx.id_attr(cls) or cls in ctx.parent:
            continue
        tables = sorted(t for t, i in ctx.table_map.items() if i["class"] == cls or
                        (i["class"] in ctx.children.get(cls, [])))
        methods = ["add(entity)", "get(id)", "update(entity)", "delete(id)", "exists(id)"]
        used = {s[2].split("(")[0] for svc in services for op in svc["operations"] for s in op["steps"] if s[1] == _repo(ctx, cls)}
        for m in sorted(used - {x.split("(")[0] for x in methods}):
            methods.append(f"{m}(...)")
        repos.append({"name": _repo(ctx, cls), "component": comp, "class": cls, "tables": tables, "methods": methods})
    return repos


def orm_mapping(ctx: Ctx, erd: dict) -> tuple[list[dict], list[str]]:
    rows, findings = [], []
    entities = {t["name"]: t for t in erd["entities"]}
    for table, info in ctx.table_map.items():
        cols = [c["name"] for c in entities[table]["columns"]]
        if info["kind"] in ("lookup", "junction"):
            rows.append({"table": table, "class": info["class"], "kind": info["kind"], "mapped": cols, "unmapped": []})
            continue
        cls = info["class"]
        if cls is None:
            findings.append(f"Table {table} has no class in the class model.")
            continue
        attrs = ctx.classes[cls]["attributes"]
        names = [snake(a["name"]) for a in attrs]
        names += [snake(a["name"]) for a in ctx.assocs if a["source"] == cls]
        names += [snake(a["target"]) for a in ctx.assocs if a["source"] == cls]
        names += [snake(a["source"]) for a in ctx.assocs if a["target"] == cls]
        if info["kind"] == "subtype":
            names.append(snake(ctx.id_attr(cls)))
        fk_cols = {fk["column"] for fk in entities[table]["foreign_keys"]}
        mapped, unmapped = [], []
        for c in cols:
            (mapped if c in fk_cols or any(n and n in c for n in names) else unmapped).append(c)
        for c in unmapped:
            if entities[table]["columns"][cols.index(c)].get("pk"):
                findings.append(f"{table}.{c} is a surrogate key: {cls} has no identifier attribute.")
            else:
                findings.append(f"{table}.{c} has no matching attribute in class {cls}.")
        rows.append({"table": table, "class": cls, "kind": info["kind"], "mapped": mapped, "unmapped": unmapped})
    for cls in ctx.classes:
        if not any(i["class"] == cls for i in ctx.table_map.values()):
            findings.append(f"Class {cls} has no table.")
    return rows, findings


def subtype_mapping(ctx: Ctx) -> list[dict]:
    rows = []
    for enum in ctx.enums.values():
        for lit in enum["literals"]:
            words = [w.lower() for w in lit.split("_")]
            for parent, kids in ctx.children.items():
                if not any(a["target"] == enum["name"] for a in ctx.assocs if a["source"] == parent):
                    continue
                kid = next((k for k in kids if snake(k).split("_")[0] in words), None)
                inherited = {a["name"] for a in ctx.classes[parent]["attributes"]}
                rows.append({"literal": lit, "class": kid or parent,
                             "fields": [a["name"] for a in ctx.classes[kid]["attributes"]
                                        if a["name"] not in inherited] if kid else []})
    return rows


def rest_endpoints(services: list[dict], ctx: Ctx) -> list[dict]:
    eps = []
    for svc in services:
        for op in svc["operations"]:
            if op.get("note", "").startswith("Internal"):
                continue
            n = op["name"]
            cls = op["returns"].replace("list[", "").replace("Impact]", "").replace("]", "")
            parent = next((p for p in op["params"] if p.get("note", "").startswith("owning")), None)
            id_param = next((p for p in op["params"] if p["name"] != "actor_id" and p["name"].endswith("_id")), None)
            if n.startswith("get_"):
                method, path = "GET", f"/{resource(cls)}/{{{id_param['name']}}}"
            elif n.startswith("delete_"):
                c = pascal(n[len("delete_"):])
                method, path = "DELETE", f"/{resource(c)}/{{{id_param['name']}}}"
            elif n.startswith("validate_"):
                method, path = "POST", "/traceability-links/validate"
            elif n.startswith("query_"):
                method, path = "GET", f"/{resource(cls)}/impact"
            elif n.startswith(("associate_", "remove_")):
                left = op["params"][1]["name"][:-3]
                sub = resource(pascal(op["params"][2]["name"].replace("_ids", "").replace("_id", "")))
                if n.startswith("associate_"):
                    method, path = "POST", f"/{resource(pascal(left))}/{{{left}_id}}/{sub}"
                else:
                    method, path = "DELETE", f"/{resource(pascal(left))}/{{{left}_id}}/{sub}/{{{op['params'][2]['name']}}}"
            elif n.startswith(("update_", "set_")) and cls in ctx.classes:
                tail = n.split("_", 1)[1].replace(snake(cls), "").strip("_")
                sub = tail.split("_")[-1] if tail and tail != "metadata" else ""
                method = "PUT" if n.startswith("set_") else "PATCH"
                path = f"/{resource(cls)}/{{{id_param['name']}}}" + (f"/{sub}" if sub else "")
            elif parent:
                method, path = "POST", f"/{resource(parent['note'].split()[-1])}/{{{parent['name']}}}/{resource(cls)}"
            else:
                method, path = "POST", f"/{resource(cls)}"
            status = {"POST": 201, "DELETE": 204}.get(method, 200)
            if n.startswith("validate_") or n.startswith("associate_"):
                status = 200
            eps.append({"method": method, "path": path, "operation": f"{svc['name']}.{n}",
                        "success": status, "errors": sorted({ERROR_CATALOG[e][0] for e in op["errors"]}),
                        "requirements": op["requirements"]})
    return eps


def state_machine(ctx: Ctx) -> dict | None:
    for enum, initial in ctx.initial.items():
        literals = ctx.enums[enum]["literals"]
        targets = []
        for r in ctx.requirements:
            m = re.search(rf"change the {enum} .*? to ([A-Z_, or]+)", r["text"])
            if m:
                targets = [t for t in re.findall(r"[A-Z_]{3,}", m.group(1)) if t in literals]
        terminal = [literals[-1]] if literals[-1] != initial else []
        transitions = []
        for s in literals:
            if s in terminal:
                continue
            for t in targets:
                if t != s:
                    transitions.append({"from": s, "to": t})
        return {"enum": enum, "initial": initial, "states": literals, "terminal": terminal,
                "transitions": transitions,
                "note": f"Targets come from the status-change requirement; {', '.join(terminal)} is treated as final "
                        "(design decision: an obsolete link is replaced, not revived)."}
    return None


def status_history(ctx: Ctx) -> dict | None:
    """A requirement that asks to record who changed a value and keep the previous value needs storage.

    Returns the history class, table, and relationships when the class and ERD have no place for them.
    """
    for r in ctx.requirements:
        who = re.search(r"record the (\w+) who made the change", r["text"])
        prev = re.search(r"retain the previous (\w+)", r["text"])
        if not (who and prev):
            continue
        enum = next((e for e in ctx.enums if e.lower().endswith(prev.group(1).lower())), None)
        cls = next((c for c in ctx.classes if mentions(r["text"], c) and
                    any(a["type"] == enum for a in ctx.all_attrs(c))), None)
        actor = who.group(1)
        if not (enum and cls) or actor not in ctx.classes:
            continue
        has_actor = any(a["source"] == cls and a["target"] == actor for a in ctx.assocs)
        if has_actor:
            continue
        owner_t, actor_t = ctx.table_of(cls), ctx.table_of(actor)
        enum_t, ts_t = ctx.table_of(enum, "lookup"), ctx.table_of("StructuredTimestamp")
        owner_pk, actor_pk, enum_pk, ts_pk = (ctx.pk_of(t) for t in (owner_t, actor_t, enum_t, ts_t))
        field = prev.group(1).lower()
        table = f"{snake(enum)}_change"
        fks = [
            {"column": owner_pk, "ref_table": owner_t, "ref_column": owner_pk, "on_delete": "CASCADE"},
            {"column": f"previous_{enum_pk}", "ref_table": enum_t, "ref_column": enum_pk},
            {"column": f"new_{enum_pk}", "ref_table": enum_t, "ref_column": enum_pk},
            {"column": f"changed_by_{actor_pk}", "ref_table": actor_t, "ref_column": actor_pk},
            {"column": "ts_changed_at", "ref_table": ts_t, "ref_column": ts_pk},
        ]
        entity = {"name": table, "columns": [
            {"name": "change_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": owner_pk, "type": "VARCHAR(64)", "pk": False, "nullable": False},
            {"name": f"previous_{enum_pk}", "type": "INT", "pk": False, "nullable": False},
            {"name": f"new_{enum_pk}", "type": "INT", "pk": False, "nullable": False},
            {"name": f"changed_by_{actor_pk}", "type": "VARCHAR(64)", "pk": False, "nullable": False},
            {"name": "ts_changed_at", "type": "INT", "pk": False, "nullable": False},
            {"name": "change_note", "type": "TEXT", "pk": False, "nullable": True},
        ], "foreign_keys": fks, "component": ctx.owner[cls]}
        attr = lambda n, t, c=(): {"name": n, "py_name": snake(n), "uml_type": t, "type": t, "constraints": list(c)}
        klass = {"name": f"{enum}Change", "abstract": False, "parent": None,
                 "attributes": [attr("changeId", "str", ["unique, immutable"]), attr(f"previous{pascal(field)}", enum),
                                attr(f"new{pascal(field)}", enum), attr("changeNote", "str")],
                 "references": [{"name": f"{snake(cls)}_id", "type": "str", "via": "changeOf"},
                                {"name": f"changed_by_{snake(actor)}_id", "type": "str", "via": "changedBy"},
                                {"name": "changed_at", "type": "StructuredTimestamp", "via": "changedAt"}],
                 "operations": [], "component": ctx.owner[cls]}
        return {
            "requirement": r["id"], "owner_class": cls, "table": table, "entity": entity, "class": klass,
            "relationships": [{"parent": fk["ref_table"], "child": table, "fk_column": fk["column"],
                               "parent_column": fk["ref_column"], "cardinality": "1:N",
                               "on_delete": fk.get("on_delete", "RESTRICT")} for fk in fks],
            "finding": (f"{r['id']} requires recording the {actor} who changed {cls}.{field} and keeping the previous "
                        f"{field}, but neither class {cls} nor table {owner_t} has a place for either. The LLD adds "
                        f"class {enum}Change and table {table} (one row per change, actor NOT NULL); rows are deleted "
                        f"with their {cls} because FR-16 does not list them as blockers."),
        }
    return None


def _class_fields(cls_rec: dict, by_name: dict) -> list[str]:
    names, cur = [], cls_rec
    while cur:
        names += [a["py_name"] for a in cur["attributes"]] + [r["name"] for r in cur["references"]]
        cur = by_name.get(cur["parent"]) if cur.get("parent") else None
    return names


def bind_use_case_operations(domain: list[dict], services: list[dict]) -> list[dict]:
    """Attach every modelled use-case operation to its owning domain class.

    Part B detailed use cases must not be hanging functions: each one is a method
    on the class the use-case name refers to (Artifact.register_artifact, …).
    Persistence stays on the service; the class owns the domain behaviour.
    """
    by_name = {c["name"]: c for c in domain}
    bindings = []
    seen_methods: set[tuple[str, str]] = set()
    for svc in services:
        for op in svc["operations"]:
            uc = op.get("use_case") or ""
            if uc.startswith("("):
                continue
            cls_name = op.get("owning_class")
            if not cls_name or cls_name not in by_name:
                continue
            method_name = snake(op["name"])
            existing = {snake(o.get("name", "")) for o in by_name[cls_name]["operations"]}
            if "validate" in method_name and "is_link_valid" in existing:
                bound = "is_link_valid"
            else:
                bound = method_name
                if (cls_name, bound) not in seen_methods and bound not in existing:
                    cls_rec = by_name[cls_name]
                    fields = set(_class_fields(cls_rec, by_name))
                    params = [p for p in op["params"] if p["name"] != "actor_id"]
                    matching = [p["name"] for p in params if p["name"] in fields]
                    factory = bound.startswith(("register_", "create_", "attach_", "configure_"))
                    if factory and matching:
                        body = ["return cls(" + ", ".join(f"{n}={n}" for n in matching) + ")"]
                    elif matching and bound.startswith(("update_", "set_")):
                        body = []
                        for p in params:
                            if p["name"] not in fields:
                                continue
                            if p.get("optional"):
                                body += [f"if {p['name']} is not None:", f"    self.{p['name']} = {p['name']}"]
                            else:
                                body.append(f"self.{p['name']} = {p['name']}")
                        body.append("return self")
                        factory = False
                    elif bound.startswith("associate_") and "stakeholder_ids" in fields:
                        body = ["self.stakeholder_ids = list(stakeholder_ids)", "return self"]
                        factory = False
                    else:
                        body = [
                            "raise NotImplementedError("
                            "'this class operation is invoked by the service, which then persists')"
                        ]
                    cls_rec["operations"].append({
                        "name": bound,
                        "params": "",
                        "params_refined": [
                            {"name": p["name"],
                             "type": p["type"] + (" | None" if p.get("optional") else "")}
                            for p in params
                        ],
                        "returns": op["returns"],
                        "doc": (f"Use case '{uc}' ({', '.join(op['requirements']) or '—'}). "
                                f"Owned by class {cls_name}; not a free function."),
                        "body": body,
                        "factory": factory,
                        "use_case": uc,
                        "requirements": op["requirements"],
                    })
                seen_methods.add((cls_name, bound))
            op["class_operation"] = f"{cls_name}.{bound}"
            if not any(st[1] == cls_name for st in op["steps"]):
                insert_at = 1 if op["steps"] and op["steps"][0][1] == "AccessControl" else 0
                op["steps"].insert(insert_at, ("Service", cls_name, f"{bound}(...)"))
            bindings.append({
                "use_case": uc,
                "owning_class": cls_name,
                "class_operation": f"{cls_name}.{bound}",
                "service_operation": f"{svc['name']}.{op['name']}",
                "requirements": op["requirements"],
            })
    # one row per use case (first bound operation)
    unique, seen_uc = [], set()
    for b in bindings:
        if b["use_case"] in seen_uc:
            continue
        seen_uc.add(b["use_case"])
        unique.append(b)
    return unique


def build_lld(req_msg: dict, model_msg: dict, hld: dict) -> dict:
    ctx = Ctx(req_msg, model_msg, hld)
    use_cases = model_msg["use_case_model"]["use_cases"]
    history = status_history(ctx)
    if history:
        ctx.relationships += history["relationships"]
    deletes = delete_operations(ctx)

    services = []
    for comp in hld["components"]:
        ops = []
        for uc in use_cases:
            if ctx.uc_comp[uc["name"]] == comp["name"]:
                ops.extend(derive_operations(ctx, uc, use_cases))
        ops.extend(deletes.get(comp["name"], []))
        for cls in comp["classes"]:
            if ctx.id_attr(cls) and cls not in ctx.parent:
                ops.append({"name": f"get_{snake(cls)}", "use_case": "(support) read by id", "requirements": [],
                            "owning_class": cls,
                            "params": [_p(snake(ctx.id_attr(cls)), "str")], "returns": cls,
                            "errors": ["NotFoundError"], "preconditions": [], "postconditions": [],
                            "steps": [("Service", _repo(ctx, cls), "get(id)")]})
        services.append({"name": _service_name(comp["name"]), "component": comp["name"],
                         "interface": comp["interface"], "operations": ops})

    for svc in services:
        for op in svc["operations"]:
            if op["name"].startswith("validate_") and svc["component"] != "Traceability Management":
                trace = next(s for s in services if s["component"] == "Traceability Management")
                trace["operations"].append({
                    "name": "validate_proposed_link", "use_case": op["use_case"], "requirements": op["requirements"],
                    "owning_class": op.get("owning_class") or "TraceabilityRule",
                    "params": [_p("source_artifact_id", "str"), _p("target_artifact_id", "str"), _p("kind", "TraceLinkKind")],
                    "returns": "ValidationResult", "errors": ["NotFoundError"],
                    "preconditions": ["Both artifacts exist."], "postconditions": ["No data is written."],
                    "steps": [("Service", "ArtifactRepository", "get(source_artifact_id)"),
                              ("Service", "ArtifactRepository", "get(target_artifact_id)"),
                              ("Service", svc["name"], "validate_traceability_link(source, target, kind)")],
                })
                op["note"] = "Internal: called by TraceabilityService; exposed via POST /traceability-links/validate."

    domain = []
    for name, cls in ctx.classes.items():
        attrs = []
        for a in cls["attributes"]:
            cons = []
            if a["name"] in ctx.ranges:
                lo, hi = ctx.ranges[a["name"]]
                cons.append(f"{lo} <= value <= {hi}")
            if a["name"] in ctx.value_sets:
                cons.append("one of " + ", ".join(ctx.value_sets[a["name"]]))
            if a["name"] == ctx.id_attr(name) and name not in ctx.parent:
                cons.append("unique, immutable")
            attrs.append({"name": a["name"], "py_name": snake(a["name"]), "uml_type": a["type"],
                          "type": _attr_type(ctx, name, a), "constraints": cons})
        refs = []
        for a in ctx.assocs:
            role = re.match(r"(\w+)Of$", a["name"])
            if a["target"] == name and a.get("source_mult") == "1" and a.get("target_mult") == "*":
                refs.append({"name": f"{snake(a['source'])}_id", "type": "str", "via": a["name"]})
            elif a["target"] == name and role:
                refs.append({"name": f"{role.group(1)}_{snake(a['source'])}_id", "type": "str", "via": a["name"]})
            if a["source"] != name or role or (a.get("source_mult") == "1" and a.get("target_mult") == "*"):
                continue
            t = a["target"]
            if t in ctx.enums:
                refs.append({"name": snake(t) if a.get("target_mult") == "1" else snake(a["name"]),
                             "type": t if a.get("target_mult") == "1" else f"list[{t}]", "via": a["name"]})
            elif a.get("target_mult") == "1":
                if ctx.id_attr(t):
                    refs.append({"name": f"{snake(a['name'])}_{snake(t)}_id", "type": "str", "via": a["name"]})
                else:
                    refs.append({"name": snake(a["name"]), "type": t, "via": a["name"]})
            else:
                refs.append({"name": f"{snake(t)}_ids", "type": "list[str]", "via": a["name"]})
        domain.append({"name": name, "abstract": cls.get("kind") == "abstract", "parent": ctx.parent.get(name),
                       "attributes": attrs, "references": refs,
                       "operations": cls.get("operations", []), "component": ctx.owner[name]})

    findings = []
    smap = subtype_mapping(ctx)
    for c in list(domain):
        orphan = [r["literal"] for r in smap if r["class"] == c["name"]]
        if c["abstract"] and orphan:
            generic = f"Generic{c['name']}"
            domain.append({"name": generic, "abstract": False, "parent": c["name"], "attributes": [],
                           "references": [], "operations": [], "component": c["component"]})
            for r in smap:
                if r["class"] == c["name"]:
                    r["class"] = generic
            findings.append(
                f"{c['name']} is abstract in the class model, but {' and '.join(orphan)} have no subtype class. "
                f"The LLD adds the concrete class {generic} for them; it stores only base {c['name']} columns.")

    by_name = {c["name"]: c for c in domain}

    dropped_columns = []
    for c in domain:
        parent = by_name.get(c["parent"])
        if not parent:
            continue
        inherited = {a["py_name"] for a in parent["attributes"]}
        sub_tables = [t for t, i in ctx.table_map.items() if i["class"] == c["name"] and i["kind"] == "subtype"]
        for a in [a for a in c["attributes"] if a["py_name"] in inherited]:
            field = a["py_name"]
            c["attributes"].remove(a)
            dropped_columns += [[t, field] for t in sub_tables]
            columns = ", ".join(f"{t}.{field}" for t in sub_tables)
            findings.append(
                f"{c['name']} redeclares attribute '{field}' already inherited from {parent['name']}, and the "
                f"ERD repeats it as {columns}. The LLD keeps the inherited field only and the DDL omits the "
                f"duplicate column, so an artifact has one {field}.")

    def fields_of(cls_name):
        out = []
        while cls_name in by_name:
            c = by_name[cls_name]
            out += [(a["py_name"], a["type"]) for a in c["attributes"]] + [(r["name"], r["type"]) for r in c["references"]]
            cls_name = c["parent"]
        return out

    for c in domain:
        for op in c["operations"]:
            if op.get("params_refined"):
                continue
            params = [{"name": p.split(":")[0].strip(), "type": p.split(":")[1].strip()}
                      for p in str(op.get("params") or "").split(",") if p.strip()]
            texts = [r for r in ctx.requirements if op["name"] in r["text"]]
            list_fields = [(n, t[5:-1]) for n, t in fields_of(c["name"]) if t.startswith("list[")]
            for _fname, enum in list_fields:
                reachable = any(p["type"] == enum or any(t == enum for _, t in fields_of(p["type"])) for p in params)
                if not reachable and any(mentions(r["text"], enum) for r in texts):
                    pname = snake(enum).split("_")[-1]
                    params.append({"name": pname, "type": enum})
                    findings.append(
                        f"{c['name']}.{op['name']}({op['params']}) has no {enum} parameter, but "
                        f"{', '.join(r['id'] for r in texts)} makes validity depend on the selected {enum}. "
                        f"The LLD adds '{pname}: {enum}'.")
            conds = []
            for fname, enum in list_fields:
                for p in params:
                    if p["type"] == enum:
                        conds.append(f"{p['name']} in self.{fname}")
                    for f2, t2 in fields_of(p["type"]):
                        if t2 == enum:
                            conds.append(f"{p['name']}.{f2} in self.{fname}")
            op["params_refined"] = params
            op["doc"] = f"Realises {', '.join(r['id'] for r in texts) or 'the model operation'}: True only if every condition holds."
            op["body"] = ["return " + " and ".join(conds)] if conds else ["raise NotImplementedError"]

    for k in ctx.value_sets:
        holders = [c["name"] for c in ctx.classes.values() if any(a["name"] == k and a["type"] == "String" for a in c["attributes"])]
        if holders:
            findings.append(f"{', '.join(holders)}.{k} is typed String in the class model; the requirements fix the set "
                            f"{{{', '.join(ctx.value_sets[k])}}}, so the LLD types it as enum {pascal(k)} with a CHECK constraint.")

    extra_enums = [{"name": pascal(k), "literals": v, "reason": f"closed value set for {k} in the requirements"}
                   for k, v in ctx.value_sets.items()]
    orm, orm_findings = orm_mapping(ctx, model_msg["erd_model"])
    findings += orm_findings

    extra_entities = []
    if history:
        domain.append(history["class"])
        extra_entities.append(history["entity"])
        orm.append({"table": history["table"], "class": history["class"]["name"], "kind": "entity",
                    "mapped": [c["name"] for c in history["entity"]["columns"]], "unmapped": []})
        findings.append(history["finding"])
        repo = _repo(ctx, history["owner_class"])
        for svc in services:
            for op in svc["operations"]:
                if history["requirement"] in op["requirements"] and op["name"].startswith("update_"):
                    op["steps"].insert(-1, ("Service", repo, f"add_status_change({history['class']['name']})"))
                    op["postconditions"] = [
                        f"The new value follows a permitted transition; a {history['class']['name']} row stores the "
                        f"previous value, new value, actor_id, time, and change_note."]
    repositories = build_repositories(ctx, services)
    if history:
        next(r for r in repositories if r["name"] == _repo(ctx, history["owner_class"]))["tables"].append(history["table"])

    bindings = bind_use_case_operations(domain, services)

    return {
        "services": services,
        "repositories": repositories,
        "extra_entities": extra_entities,
        "domain": domain,
        "enumerations": list(ctx.enums.values()) + extra_enums,
        "dtos": [
            {"name": "ValidationResult", "fields": ["valid: bool", "rule_id: str | None", "message: str"]},
            {"name": "ArtifactImpact", "fields": ["artifact: Artifact", "outgoing_links: list[TraceabilityLink]",
                                                  "incoming_links: list[TraceabilityLink]"]},
        ],
        "subtype_mapping": smap,
        "orm_mapping": orm,
        "design_findings": findings,
        "dropped_columns": dropped_columns,
        "api": rest_endpoints(services, ctx),
        "errors": [{"name": k, "http": v[0], "meaning": v[1]} for k, v in ERROR_CATALOG.items()],
        "state_machine": state_machine(ctx),
        "ranges": ctx.ranges,
        "value_sets": ctx.value_sets,
        "use_case_class_bindings": bindings,
        "algorithms": [
            {"name": "isLinkValid (closed-world rule check)",
             "requirements": ["FR-07", "FR-15"],
             "steps": [
                 "Load every TraceabilityRule with its permitted TraceLinkKind values and applicable ArtifactType values.",
                 "For each rule: if kind is permitted AND source.artifactType is applicable AND target.artifactType is applicable, return valid with that ruleId.",
                 "If no rule matches, return invalid with message 'No TraceabilityRule permits <kind> from <sourceType> to <targetType>'.",
             ]},
            {"name": "Safe delete",
             "requirements": ["FR-16", "NFR-02"],
             "steps": [
                 "Load the record; raise NotFoundError if missing.",
                 "Ask the repository whether any Version, TraceEvidence, TraceabilityLink, or junction row references it.",
                 "If referenced, raise ReferencedEntityError listing the referencing tables; otherwise delete inside one transaction.",
                 "The database repeats the check through ON DELETE RESTRICT, so a race between check and delete still fails safely.",
             ]},
            {"name": "Register artifact with subtype",
             "requirements": ["FR-01", "FR-10"],
             "steps": [
                 "Validate artifact_type against ArtifactType.",
                 "Insert the artifact row.",
                 "Look up the subtype class for the type (subtype mapping table); if one exists, require its fields in subtype_attributes and insert the subtype row in the same transaction.",
                 "Reject subtype_attributes for SIMULATION_OUTPUT and INTERFACE_DEFINITION, which have no subtype.",
             ]},
        ],
    }
