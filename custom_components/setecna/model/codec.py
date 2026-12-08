"""Codifica dei valori del portale s5a.eu.

Il portale restituisce e accetta solo stringhe di interi. Un Codec abbina la lettura
(valore grezzo → valore mostrato in HA) alla scrittura (valore HA → valore grezzo), così
le due direzioni non possono divergere.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

# 32768/32769 (0x8000/0x8001) = sonda assente o non ancora letta
# (32768 compare per un ciclo quando si collega una sonda nuova: 3276,8 °C)
MISSING = ("32768", "32769")


def is_missing(raw) -> bool:
    return raw is None or str(raw) in MISSING


def present(raw) -> bool:
    """Valore realmente letto: né assente né marcato come sonda mancante."""
    return not is_missing(raw)


def s16(raw) -> int | None:
    """Intero con segno a 16 bit (complemento a due)."""
    try:
        v = int(raw)
    except (TypeError, ValueError):
        return None
    return v - 65536 if v >= 32768 else v


def d10(raw) -> float | None:
    """Temperatura D10 con segno; None se sonda assente."""
    if is_missing(raw):
        return None
    v = s16(raw)
    return None if v is None else round(v / 10, 1)


def e10(value) -> str:
    """Inverso di d10: decimi con segno, int16 in complemento a due come il portale."""
    v = int(round(float(value) * 10))
    return str(v + 65536 if v < 0 else v)


@dataclass(frozen=True)
class Codec:
    """Coppia lettura/scrittura di un parametro."""

    name: str
    _decode: Callable[[str], Any]
    _encode: Callable[[Any], str] = str
    missing_is_none: bool = False  # 32768/32769 → None (sonde)
    labels: tuple[str, ...] = field(default=())  # stati possibili, per gli enum

    def decode(self, raw) -> Any:
        """Valore mostrato in HA; None se assente o non interpretabile."""
        if raw is None or raw == "":
            return None
        if self.missing_is_none and raw in MISSING:
            return None
        try:
            return self._decode(raw)
        except (ValueError, TypeError):
            return None

    def encode(self, value) -> str:
        """Valore grezzo da inviare al portale (putmprop)."""
        return self._encode(value)


def _uint16(raw) -> int | None:
    v = int(raw)
    return v if 0 <= v < 65535 else None  # 65535 = uscita non configurata


def _signed_power(raw) -> float:
    v = int(raw)
    return round((v - 65536) / 100 if v >= 32768 else v / 100, 2)


RAW = Codec("raw", lambda r: r)
# intero scritto così com'è (es. portate dei deumidificatori): HA passa sempre un float,
# ma il portale lavora solo con interi, come per tutti gli altri parametri → "70", non "70.0"
INT = Codec("int", lambda r: r, lambda v: str(int(round(float(v)))))
TIMESTAMP = Codec("timestamp", lambda r: r)  # già ISO dal client
BINARY = Codec("binary", lambda r: r == "1")
SDIV10 = Codec("sdiv10", d10, e10, missing_is_none=True)
DIV10 = Codec("div10", lambda r: round(int(r) / 10, 1), lambda v: str(int(round(float(v) * 10))),
              missing_is_none=True)
MUL10 = Codec("mul10", lambda r: int(r) * 10, lambda v: str(int(float(v) / 10)), missing_is_none=True)
UINT16 = Codec("uint16", _uint16)
SIGNED_POWER = Codec("signed_power", _signed_power, missing_is_none=True)


def enum(mapping: Mapping[str, str], default_raw: str = "0") -> Codec:
    """Enum raw → etichetta; in scrittura etichetta → raw (sconosciuta → default_raw)."""
    decode_map = dict(mapping)
    encode_map = {label: raw for raw, label in decode_map.items()}
    return Codec("enum", lambda r: decode_map.get(r, r),
                 lambda v: encode_map.get(v, default_raw),
                 labels=tuple(dict.fromkeys(decode_map.values())))
