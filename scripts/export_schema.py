"""Export the canonical pydantic contract to JSON Schema for the web app.

  uv run python scripts/export_schema.py          write web/src/contract/schema.json
  uv run python scripts/export_schema.py --check  fail if the file is out of date
"""

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from multitude import contracts as c

OUT = Path(__file__).resolve().parents[1] / "web" / "src" / "contract" / "schema.json"


class Contracts(BaseModel):
    """Root that references every exchanged type, so all of them land in $defs."""

    project: c.Project
    option: c.DesignOption
    params: c.DesignParams
    brief: c.Brief
    run: c.StudyRun
    site: c.SiteSummary
    appraisal: c.SiteAppraisal
    refresh: c.RefreshInfo


def _strip_property_titles(node):
    """Pydantic titles every property; json2ts would then make an alias type for each one."""
    if isinstance(node, dict):
        for prop in node.get("properties", {}).values():
            prop.pop("title", None)
        for v in node.values():
            _strip_property_titles(v)
    elif isinstance(node, list):
        for v in node:
            _strip_property_titles(v)


def build() -> str:
    schema = Contracts.model_json_schema()
    _strip_property_titles(schema)
    schema["title"] = "Contracts"
    schema["description"] = f"Generated from backend/multitude/contracts.py ({c.SCHEMA_VERSION})"
    return json.dumps(schema, indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    text = build()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit("schema.json is out of date: run scripts/export_schema.py and gen:types")
        print("schema.json up to date")
    else:
        OUT.write_text(text)
        print(f"wrote {OUT}")
