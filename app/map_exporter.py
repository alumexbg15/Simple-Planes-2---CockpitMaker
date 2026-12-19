"""Convierte el mapa exportado por NethTelemetry.dll en map_data.h (RGB565 PROGMEM) para ESP32."""

import json
import os
from PIL import Image

from app.paths import get_data_dir, get_resource_path

MAX_MAP_PIXELS = 240000  # ~480 KB max en Flash (ej. 256x768 para 1:3 o 480x480 para 1:1)
MAX_MAP_DIM = 768


def get_exported_map_dir() -> str:
    local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(local_app, "Ecosistema_ButtonBox_SP2", "sp2_map")


def get_map_export_status() -> dict:
    """Devuelve información sobre si ya existe un mapa real exportado desde SimplePlanes 2."""
    mdir = get_exported_map_dir()
    json_path = os.path.join(mdir, "sp2_map.json")
    hm_path = os.path.join(mdir, "sp2_heightmap.bmp")
    mm_path = os.path.join(mdir, "sp2_minimap.bmp")
    img_path = mm_path if os.path.isfile(mm_path) else (hm_path if os.path.isfile(hm_path) else None)
    if not os.path.isfile(json_path) or not img_path:
        return {
            "exists": False,
            "dir": mdir,
            "message": "Aún no se ha exportado el mapa desde SimplePlanes 2 (entra en vuelo 3 segs con el plugin activo).",
        }
    try:
        with open(json_path, "r", encoding="utf-8-sig") as f:
            meta = json.load(f)
        return {
            "exists": True,
            "dir": mdir,
            "json_path": json_path,
            "img_path": img_path,
            "locations_count": len(meta.get("locations", [])),
            "world_size": (meta.get("worldSizeX", 15000), meta.get("worldSizeZ", 15000)),
            "message": f"Mapa SP2 listo ({os.path.basename(img_path)}, {len(meta.get('locations', []))} ubicaciones).",
        }
    except Exception as e:
        return {"exists": False, "dir": mdir, "message": f"Error leyendo mapa exportado: {e}"}


def _rgb888_to_rgb565(r: int, g: int, b: int) -> int:
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def _compute_target_size(world_sx: float, world_sz: float) -> tuple[int, int]:
    """Calcula dimensiones con píxeles cuadrados manteniendo proporción dentro de MAX_MAP_PIXELS."""
    sx = max(100.0, world_sx)
    sz = max(100.0, world_sz)
    ratio = sx / sz
    if ratio >= 1.0:
        w = MAX_MAP_DIM
        h = max(64, int(round(w / ratio)))
    else:
        h = MAX_MAP_DIM
        w = max(64, int(round(h * ratio)))

    if w * h > MAX_MAP_PIXELS:
        scale = (MAX_MAP_PIXELS / float(w * h)) ** 0.5
        w = max(64, int(w * scale))
        h = max(64, int(h * scale))
    return w, h


def _filter_locations(raw_locs: list[dict], ox: float, oz: float, sx: float, sz: float) -> list[dict]:
    """Filtra ubicaciones corruptas/fuera de rango y prioriza aeropuertos/pistas."""
    margin_x = max(15000.0, sx * 0.5)
    margin_z = max(15000.0, sz * 0.5)
    min_x, max_x = ox - margin_x, ox + sx + margin_x
    min_z, max_z = oz - margin_z, oz + sz + margin_z

    clean: list[dict] = []
    for loc in raw_locs:
        name = str(loc.get("name", "")).strip()
        if not name:
            continue
        try:
            lx = float(loc.get("x", 0.0))
            lz = float(loc.get("z", 0.0))
        except (TypeError, ValueError):
            continue
        if not (min_x <= lx <= max_x and min_z <= lz <= max_z):
            continue
        if "catapult" in name.lower() and abs(lx) < 100.0 and abs(lz) < 100.0:
            continue

        nl = name.lower()
        is_rw = bool(loc.get("runway")) or any(
            k in nl for k in ("airport", "airfield", "station", "runway", "helipad", "carrier", "ship")
        )
        clean.append({"name": name, "x": lx, "z": lz, "runway": is_rw})

    clean.sort(key=lambda item: (not item["runway"], item["name"]))
    return clean[:48]


def generate_map_header(output_header_path: str) -> tuple[bool, str]:
    """Genera map_data.h a partir del mapa exportado por SimplePlanes 2."""
    status = get_map_export_status()
    if not status["exists"]:
        return False, status["message"]

    with open(status["json_path"], "r", encoding="utf-8-sig") as f:
        meta = json.load(f)

    ox = float(meta.get("worldOriginX", -7500.0))
    oz = float(meta.get("worldOriginZ", -7500.0))
    sx = float(meta.get("worldSizeX", 15000.0))
    sz = float(meta.get("worldSizeZ", 15000.0))
    locations = _filter_locations(meta.get("locations", []), ox, oz, sx, sz)

    map_w, map_h = _compute_target_size(sx, sz)
    img = Image.open(status["img_path"]).convert("RGB")
    if not meta.get("northUp", False) and os.path.basename(status["img_path"]).lower() == "sp2_heightmap.bmp":
        img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    if img.size != (map_w, map_h):
        img = img.resize((map_w, map_h), Image.Resampling.BILINEAR)

    pixels = list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())

    lines: list[str] = [
        "#pragma once",
        "#include <Arduino.h>",
        "",
        "// Generado automaticamente desde SimplePlanes 2 (NethTelemetry)",
        "#define SP2_MAP_IS_REAL 1",
        f"#define SP2_MAP_W {map_w}",
        f"#define SP2_MAP_H {map_h}",
        f"#define SP2_WORLD_ORIGIN_X {ox:.2f}f",
        f"#define SP2_WORLD_ORIGIN_Z {oz:.2f}f",
        f"#define SP2_WORLD_SIZE_X {sx:.2f}f",
        f"#define SP2_WORLD_SIZE_Z {sz:.2f}f",
        "",
        "struct Sp2Poi {",
        "  const char* name;",
        "  float x;",
        "  float z;",
        "  bool runway;",
        "};",
        "",
        f"#define SP2_POI_COUNT {len(locations)}",
        "static const Sp2Poi SP2_POIS[] = {",
    ]

    for loc in locations:
        cname = str(loc["name"])[:22].replace("\\", "\\\\").replace('"', '\\"')
        lines.append(
            f'  {{"{cname}", {loc["x"]:.1f}f, {loc["z"]:.1f}f, {"true" if loc["runway"] else "false"}}},'
        )
    if not locations:
        lines.append('  {"Origin", 0.0f, 0.0f, true}')
    lines.append("};")
    lines.append("")
    lines.append(f"static const uint16_t SP2_MAP_RGB565[{map_w * map_h}] PROGMEM = {{")

    for i in range(0, len(pixels), 16):
        chunk = pixels[i:i + 16]
        hex_vals = ",".join(f"0x{_rgb888_to_rgb565(r, g, b):04X}" for r, g, b in chunk)
        lines.append("  " + hex_vals + ",")
    lines.append("};")
    lines.append("")

    os.makedirs(os.path.dirname(output_header_path), exist_ok=True)
    with open(output_header_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return True, f"map_data.h generado ({map_w}x{map_h}, {len(locations)} aeropuertos/POIs)."


def sync_map_header_to_project() -> tuple[bool, str]:
    """Actualiza map_data.h en sketches_telemetria/TFT_ESP32_Mapa y en build_sketches."""
    targets = []
    res_hdr = get_resource_path("sketches_telemetria", "TFT_ESP32_Mapa", "map_data.h")
    if os.path.isdir(os.path.dirname(res_hdr)):
        targets.append(res_hdr)
    build_hdr = os.path.join(get_data_dir(), "build_sketches", "TFT_ESP32_Mapa", "map_data.h")
    targets.append(build_hdr)

    last_msg = ""
    any_ok = False
    for t in targets:
        try:
            ok, msg = generate_map_header(t)
            last_msg = msg
            if ok:
                any_ok = True
        except Exception as e:
            last_msg = str(e)
    return any_ok, last_msg
