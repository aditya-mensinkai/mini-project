"""
About API (Phase 4c).

GET /api/about
- original_project, maintainer, license summary
- citations parsed from CITATION.cff (PyYAML)
- contributions parsed from docs/contributions.md
  (contributions_filled:false while TODO marker present)
- data_provenance: "synthetic BMPs only; no ISRO data used yet"
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, Request

router = APIRouter()

DATA_PROVENANCE = "synthetic BMPs only; no ISRO data used yet"
TODO_MARKER = "TODO"


def _parse_citations() -> list[dict[str, Any]]:
    """Parse citations from CITATION.cff."""
    cff_path = Path("CITATION.cff")
    if not cff_path.exists():
        return []
    try:
        data = yaml.safe_load(cff_path.read_text())
    except Exception:
        return []
    citations = []
    if isinstance(data, dict):
        citations.append({
            "title": data.get("title"),
            "message": data.get("message"),
            "authors": data.get("authors", []),
            "repository_code": data.get("repository-code"),
            "version": data.get("version"),
            "date_released": data.get("date-released"),
            "license": data.get("license"),
        })
    return citations


def _parse_contributions() -> tuple[list[dict[str, Any]], bool]:
    """Parse contributions from docs/contributions.md.

    Returns (sections, contributions_filled). contributions_filled is False
    while any section body contains the TODO marker.
    """
    path = Path("docs/contributions.md")
    if not path.exists():
        return [], False

    text = path.read_text()
    sections: list[dict[str, Any]] = []
    current_heading = None
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_heading, current_lines
        if current_heading is not None:
            body = "\n".join(current_lines).strip()
            sections.append({
                "heading": current_heading,
                "body": body,
            })
        current_heading = None
        current_lines = []

    filled = True
    for line in text.splitlines():
        if line.startswith("#"):
            flush()
            current_heading = line.lstrip("#").strip()
        else:
            current_lines.append(line)
            if TODO_MARKER in line:
                filled = False
    flush()

    return sections, filled


@router.get("/about")
async def about(request: Request) -> dict[str, Any]:
    """Return project, maintainer, license, citations, and contributions info."""
    citations = _parse_citations()
    contributions, contributions_filled = _parse_contributions()

    return {
        "original_project": {
            "name": "shwfs-ao-pipeline",
            "url": "https://github.com/sciencebanda09/shwfs-ao-pipeline",
            "author": "Shashank Dev",
            "license": "MIT",
        },
        "maintainer": {
            "name": "Aditya Mensinkai",
            "fork": "https://github.com/aditya-mensinkai/mini-project",
        },
        "license": {
            "id": "MIT",
            "summary": "Permissions: commercial use, modifications, distribution, private use. "
                       "Limitations: liability, warranty. Conditions: license and copyright notice.",
        },
        "citations": citations,
        "contributions": contributions,
        "contributions_filled": contributions_filled,
        "data_provenance": DATA_PROVENANCE,
    }
