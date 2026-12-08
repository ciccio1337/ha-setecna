"""Nomi degli elementi dell'impianto dai descrittori *_DESCR (porting di jsZoneDesc)."""
from __future__ import annotations

# Tabella nomi predefiniti del portale (ows2/js/jq_orionws_bs.js)
_DESCR_NAMES = [
    "Zona", "Scala", "Soggiorno", "Cucina", "Salotto", "Camera", "Corridoio",
    "Disimpegno", "Bagno", "Bagno Vasca", "Bagno Doccia", "Lavanderia", "Ufficio",
    "Reception", "Magazzino", "Laboratorio", "Ingresso", "Zona giorno", "Zona notte",
    "Sala da Pranzo", "Cameretta", "Studio", "Integrazione", "Termoarredo",
]


def descr_label(raw: dict[str, str], key: str) -> str | None:
    """Decodifica un descrittore *_DESCR come fa il portale (jsZoneDesc).

    - 240-255 → _FREEDESC1-16 (nomi liberi), es. 247 → _FREEDESC8
    - 192-239 → _XFREEDESC1-48 (nomi liberi estesi), es. 192 → _XFREEDESC1
    - < 192   → tabella fissa: tipo = (code >> 3) & 0x1f, sottocodice = code & 7
                (es. 24 → "Cucina", 168 → "Studio", 42 → "Camera 2")
    """
    try:
        d = int(raw.get(key, "0"))
    except (ValueError, TypeError):
        return None
    if d <= 0:
        return None
    if d >= 240:
        return raw.get(f"_FREEDESC{d - 239}") or None
    if d >= 192:
        return raw.get(f"_XFREEDESC{d - 191}") or None
    kind, sub = (d >> 3) & 0x1F, d & 0x07
    if kind >= len(_DESCR_NAMES):
        return None  # "n.d." nel portale
    return _DESCR_NAMES[kind] + (f" {sub}" if sub else "")
