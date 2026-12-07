"""Generic org-scoped listing helper with search/filter/sort/pagination."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


class SortError(ValueError):
    pass


def paginate(
    db: Session,
    stmt: Select,
    order_by: Any = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Any], int]:
    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    if order_by is not None:
        stmt = stmt.order_by(order_by)
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return list(rows), int(total)


def apply_sort(stmt: Select, model: Any, sort: str | None, default: Any = None) -> Any:
    if not sort:
        return stmt.order_by(default) if default is not None else stmt
    desc = sort.startswith("-")
    field = sort.lstrip("-")
    col = getattr(model, field, None)
    if col is None or field.startswith("_"):
        return stmt.order_by(default) if default is not None else stmt
    return stmt.order_by(col.desc() if desc else col.asc())


def org_get(db: Session, model: Any, organisation_id: uuid.UUID, obj_id: uuid.UUID):
    return db.scalar(select(model).where(model.id == obj_id, model.organisation_id == organisation_id))
