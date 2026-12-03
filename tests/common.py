"""Dati di prova condivisi: istantanea reale di getres (sistema TGREG_3878, inverno)."""
import json
import pathlib

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "getres.json"


def load_raw() -> dict[str, str]:
    """{param_id: valore} come lo restituisce SetecnaClient.fetch() (valori stringa)."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))
