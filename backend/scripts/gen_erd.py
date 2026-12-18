"""Print a Mermaid ER diagram generated from the SQLAlchemy models (used in docs/04-data-model-erd.md).

Usage (from backend/): python scripts/gen_erd.py
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from sqlalchemy import Enum  # noqa: E402

import app.db.models  # noqa: E402,F401  (registers the tables)
from app.db.base import Base  # noqa: E402


def column_line(c) -> str:
    typ = "enum" if isinstance(c.type, Enum) else type(c.type).__name__.lower().replace("jsontype", "json")
    keys = []
    if c.primary_key:
        keys.append("PK")
    if c.foreign_keys:
        keys.append("FK")
    if not c.primary_key and not c.foreign_keys and c.unique:
        keys.append("UK")
    note = ' "encrypted"' if c.name.endswith("_enc") else (' "HMAC"' if c.name.endswith("_fp") else "")
    return f"    {typ} {c.name} {','.join(keys)}{note}".rstrip()


def main() -> None:
    out, rels = ["```mermaid", "erDiagram"], set()
    for t in sorted(Base.metadata.sorted_tables, key=lambda t: t.name):
        out.append(f"  {t.name} {{")
        out += [column_line(c) for c in t.columns]
        out.append("  }")
        for fk in t.foreign_keys:
            rels.add(f'  {fk.column.table.name} ||--o{{ {t.name} : "{fk.parent.name}"')
    out += sorted(rels)
    out.append("```")
    print("\n".join(out))


if __name__ == "__main__":
    main()
