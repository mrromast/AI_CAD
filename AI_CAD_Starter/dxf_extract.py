"""MVP extractor for DXF drawings.

Reads a DXF copy and exports text, block attributes, dimensions and basic geometry.
It does NOT modify the source drawing and does NOT read DWG directly.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import ezdxf

TEXT_TYPES = {"TEXT", "MTEXT", "ATTRIB", "ATTDEF", "MULTILEADER"}
GEOMETRY_TYPES = {"LINE", "LWPOLYLINE", "POLYLINE", "POINT", "CIRCLE", "ARC", "SPLINE", "DIMENSION", "INSERT"}


def _xyz(value: Any) -> list[float] | None:
    if value is None:
        return None
    try:
        values = list(value)
        while len(values) < 3:
            values.append(0.0)
        return [round(float(values[0]), 6), round(float(values[1]), 6), round(float(values[2]), 6)]
    except Exception:
        return None


def _safe_attr(entity: Any, name: str, default: Any = None) -> Any:
    try:
        return getattr(entity.dxf, name)
    except Exception:
        return default


def _text_of(entity: Any) -> str | None:
    kind = entity.dxftype()
    try:
        if kind == "TEXT":
            return entity.plain_text()
        if kind == "MTEXT":
            return entity.plain_text()
        if kind in {"ATTRIB", "ATTDEF"}:
            return str(_safe_attr(entity, "text", ""))
        if kind == "MULTILEADER":
            # MLeader content has several possible forms; preserve a safe string if available.
            return str(entity)
    except Exception:
        return None
    return None


def _entity_record(entity: Any, layout_name: str) -> dict[str, Any]:
    kind = entity.dxftype()
    layer = str(_safe_attr(entity, "layer", "0"))
    record: dict[str, Any] = {
        "handle": str(_safe_attr(entity, "handle", "")),
        "layout": layout_name,
        "type": kind,
        "layer": layer,
        "color_index": _safe_attr(entity, "color"),
        "linetype": _safe_attr(entity, "linetype"),
    }

    text = _text_of(entity)
    if text is not None:
        record["text"] = text

    insert = _safe_attr(entity, "insert")
    if insert is not None:
        record["insert"] = _xyz(insert)
    rotation = _safe_attr(entity, "rotation")
    if rotation is not None:
        record["rotation_deg"] = float(rotation)
    height = _safe_attr(entity, "height")
    if height is not None:
        record["text_height"] = float(height)

    if kind == "INSERT":
        record["block_name"] = str(_safe_attr(entity, "name", ""))
        attrs = []
        try:
            for attrib in entity.attribs:
                attrs.append({
                    "tag": str(_safe_attr(attrib, "tag", "")),
                    "text": str(_safe_attr(attrib, "text", "")),
                    "insert": _xyz(_safe_attr(attrib, "insert")),
                    "layer": str(_safe_attr(attrib, "layer", layer)),
                })
        except Exception:
            pass
        record["attributes"] = attrs

    if kind == "LINE":
        record["start"] = _xyz(_safe_attr(entity, "start"))
        record["end"] = _xyz(_safe_attr(entity, "end"))
    elif kind == "LWPOLYLINE":
        try:
            record["vertices_xy"] = [[round(float(p[0]), 6), round(float(p[1]), 6)] for p in entity.get_points("xy")]
            record["closed"] = bool(entity.closed)
        except Exception as exc:
            record["geometry_error"] = str(exc)
    elif kind == "POLYLINE":
        try:
            record["vertices_xyz"] = [_xyz(v.dxf.location) for v in entity.vertices]
            record["closed"] = bool(entity.is_closed)
            record["is_3d_polyline"] = bool(entity.is_3d_polyline)
        except Exception as exc:
            record["geometry_error"] = str(exc)
    elif kind == "POINT":
        record["location"] = _xyz(_safe_attr(entity, "location"))
    elif kind in {"CIRCLE", "ARC"}:
        record["center"] = _xyz(_safe_attr(entity, "center"))
        record["radius"] = _safe_attr(entity, "radius")
        if kind == "ARC":
            record["start_angle"] = _safe_attr(entity, "start_angle")
            record["end_angle"] = _safe_attr(entity, "end_angle")
    elif kind == "DIMENSION":
        try:
            record["measurement"] = float(entity.get_measurement())
        except Exception:
            record["measurement"] = None
        record["dimension_text_override"] = _safe_attr(entity, "text")
        record["defpoint"] = _xyz(_safe_attr(entity, "defpoint"))
        record["defpoint2"] = _xyz(_safe_attr(entity, "defpoint2"))
        record["defpoint3"] = _xyz(_safe_attr(entity, "defpoint3"))

    return record


def extract_dxf(file_path: str | Path) -> dict[str, Any]:
    path = Path(file_path)
    doc = ezdxf.readfile(path)
    records: list[dict[str, Any]] = []
    layout_names: list[str] = []

    # Modelspace and paperspace layouts are included. Block definitions are
    # represented through INSERT records and their attributes; they are not
    # expanded in this MVP to avoid double counting nested geometry.
    for layout in doc.layouts:
        layout_name = str(layout.name)
        layout_names.append(layout_name)
        for entity in layout:
            try:
                records.append(_entity_record(entity, layout_name))
            except Exception as exc:
                records.append({
                    "handle": str(_safe_attr(entity, "handle", "")),
                    "layout": layout_name,
                    "type": entity.dxftype(),
                    "layer": str(_safe_attr(entity, "layer", "0")),
                    "parse_error": str(exc),
                })

    layers = []
    try:
        for layer in doc.layers:
            layers.append({
                "name": str(layer.dxf.name),
                "color": _safe_attr(layer, "color"),
                "linetype": _safe_attr(layer, "linetype"),
                "is_off": bool(layer.is_off()),
                "is_frozen": bool(layer.is_frozen()),
            })
    except Exception:
        pass

    return {
        "source_file": path.name,
        "dxf_version": str(doc.dxfversion),
        "layouts": layout_names,
        "layers": layers,
        "entity_count": len(records),
        "entities": records,
        "limitations": [
            "MVP: извлекается модельное и листовое пространство, но не разворачиваются вложенные блоки и внешние ссылки.",
            "Не все proxy/custom entities Civil 3D или вертикальных продуктов могут быть прочитаны обычным DXF-парсером.",
            "Геометрическая длина дуговых полилиний и сложных кривых не рассчитывается в этом скрипте; нужна отдельная геометрическая проверка.",
            "DWG сначала нужно корректно экспортировать в DXF. Исходный DWG не изменяется."
        ]
    }


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Извлечение базовых объектов из DXF в JSON")
    parser.add_argument("input", help="Путь к файлу .dxf")
    parser.add_argument("--output", default=None, help="Путь к JSON; по умолчанию рядом с DXF")
    args = parser.parse_args()

    data = extract_dxf(args.input)
    output = Path(args.output) if args.output else Path(args.input).with_suffix(".json")
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    text_items = [e for e in data["entities"] if e.get("text")]
    print(f"DXF: {data['source_file']}")
    print(f"Объектов: {data['entity_count']}; слоёв: {len(data['layers'])}; текстовых сущностей: {len(text_items)}")
    print(f"JSON сохранён: {output}")


if __name__ == "__main__":
    main()
