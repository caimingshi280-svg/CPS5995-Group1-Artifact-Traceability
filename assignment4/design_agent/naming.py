# -*- coding: utf-8 -*-
"""Identifier helpers shared by the design derivation steps."""
from __future__ import annotations

import re

_TOKEN = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
UNCOUNTABLE = {"evidence", "metadata", "status"}


def tokens(name: str) -> list[str]:
    return _TOKEN.findall(name.replace("[]", ""))


def singular(word: str) -> str:
    w = word.lower()
    if w in UNCOUNTABLE or w.endswith(("ss", "us")) or len(w) <= 3:
        return w
    if w.endswith("ies"):
        return w[:-3] + "y"
    if w.endswith("s"):
        return w[:-1]
    return w


def plural(word: str) -> str:
    w = word.lower()
    if w in UNCOUNTABLE:
        return w
    if w.endswith("y") and w[-2:-1] not in "aeiou":
        return w[:-1] + "ies"
    if w.endswith(("s", "x", "ch", "sh")):
        return w + "es"
    return w + "s"


def norm_tokens(name: str) -> list[str]:
    return [singular(t) for t in tokens(name)]


def snake(name: str) -> str:
    return "_".join(t.lower() for t in tokens(name))


def pascal(name: str) -> str:
    return "".join(t[:1].upper() + t[1:].lower() for t in tokens(name))


def resource(class_name: str) -> str:
    parts = [t.lower() for t in tokens(class_name)]
    parts[-1] = plural(parts[-1])
    return "-".join(parts)


def mentions(text: str, name: str) -> bool:
    return re.search(rf"\b{re.escape(name)}s?\b", text) is not None
