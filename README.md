# Setecna REG — Home Assistant integration

Integrazione **custom** (HACS) per i sistemi di termoregolazione **Setecna REG**
tramite il portale cloud `s5a.eu`. **Nessun MQTT, nessun add-on**: l'integrazione
fa login al portale, mantiene la sessione (re-login automatico quando scade) e
crea le entità native HA.

Nasce per sostituire l'add-on `homeassistant-addon-setecna` (Ingordigia), che
perde la connessione MQTT e smette di aggiornare i dati: qui il polling è gestito
da un `DataUpdateCoordinator` che si ri-autentica da solo.

## Entità
- **climate** — un termostato per zona (temperatura, banda comfort/economy
  stagionale, preset *forced off/economy/comfort*, umidità se presente).
- **sensor** — temperature, setpoint, stagione, dewpoint, contatori energia,
  portate ventilazione, velocità corrente di VMC/deumidificatori (%),
  ultimo aggiornamento, ecc.

Zone, circuiti, orologi e deumidificatori prendono il nome reale configurato sul portale
(decodifica dei descrittori `*_DESCR` come in `jsZoneDesc` del portale).

I nomi delle entità sono tradotti (italiano/inglese, secondo la lingua di Home Assistant) e
preceduti dal nome del dispositivo, es. *Setecna DOT_XXXXXXX Soggiorno temperatura*: per
accorciarli basta rinominare il dispositivo (es. "Setecna"). Dalla 0.6.0 cambiano solo i
nomi mostrati: gli `entity_id` delle installazioni esistenti, lo storico e le automazioni
restano invariati.
- **binary_sensor** — stati zona/sorgenti/ingressi digitali/allarmi.
- **number** — setpoint scrivibili (zone, ACS, ventilazione, isteresi globali).
- **sensor** modo di ogni zona (off/antigelo/economy/comfort, *forzato*), decodificato da `Z{i}_ZONE_MODE`.
- **select** — forzature zona/calendario.

## Orologi (programmi settimanali)
Reverse della scheda *Orologi* del portale: 7 giorni × 6 fasce per orologio, ogni
fascia = "da quest'ora, questo modo" (`MT{orologio}{giorno}{fascia}` =
modo·2048 + ore·64 + minuti; modo 1 spento, 2 economy, 3 comfort).

- **calendar** `Orologio <nome>` — il programma della settimana come eventi
  (sola lettura), visibile nel calendario nativo di HA.
- **sensor** `Orologio <nome> prossimo cambio` — timestamp del prossimo cambio;
  attributi `modo_programmato`, `modo_successivo`, `programma` (settimana completa).
- **sensor/select** `Orologio <nome> modo attuale` / `forzatura`.
- **Editor** (entità native, una sola serie per tutti gli orologi):
  `select` orologio e giorno, 6 × (`time` ora + `select` modo), `button`
  *applica al giorno / lun-ven / sab-dom / a tutti i giorni* e *annulla modifiche*,
  `sensor` stato (allineato / modifiche da applicare). Scrive solo le fasce che cambiano.
- **Servizio** `setecna.set_clock_program`:
  ```yaml
  action: setecna.set_clock_program
  data:
    clock: Studio            # nome come sul portale o numero 1-8
    days: [weekend]          # mon…sun, weekdays, weekend, all
    slots:
      - {time: "08:00", mode: comfort}
      - {time: "18:00", mode: "off"}
  ```

## Circuiti (mandata e curva climatica)
Reverse della scheda *Circuiti* del portale; un gruppo di entità per ogni circuito
configurato (`C{i}_XREF != 0`), col nome reale del portale:

- **sensor** modo (off/antigelo/economy/comfort, *forzato*), temperatura e set di
  mandata, temperatura di ritorno (se c'è la sonda), apertura valvola % (0 anche quando la
  centralina comanda la chiusura), tipo di regolazione invernale/estiva.
- **number** curva invernale comfort/economy (mandata con esterna a -10/punto fisso,
  0, +10, +20 °C), curva estiva (+10…+40 °C), correzione inverno/estate (passo 0,5 °C).
- **image** `Circuito <nome> curva climatica` — grafico SVG della curva della stagione
  attiva con il punto di lavoro (T esterna → set mandata); attributi `set_curva_comfort`
  / `set_curva_economy` = valore della curva alla temperatura esterna attuale.

Le temperature sono int16 in decimi: i valori negativi (esterna, correzioni) ora sono
letti e scritti col segno, come fa il portale.

## Calendario stagionale
8 date (giorno/mese, ripetute ogni anno) che cambiano climatizzazione
(off/inverno/estate/auto), ACS e VMC: `switch` *Calendario stagionale* (abilitazione),
e per ogni slot `date`, `select` climatizzazione (*non usato* svuota lo slot),
`switch` ACS e VMC.

I parametri esposti rispecchiano il modello dell'add-on originale (zone 1-32,
ACS, sorgenti, deumidificatori, contatori energia, calendari, ingressi).

## Installazione
1. HACS → repository custom → questo repo (categoria *Integration*).
2. Riavvia HA.
3. *Impostazioni → Dispositivi e servizi → Aggiungi → Setecna REG*.
4. Inserisci **ID sistema**, **email** e **password** del portale s5a.eu.

## Note
- Valore grezzo `32769` = sensore non collegato → entità *non disponibile*.
- `readonly`: per default i setpoint sono scrivibili; il portale Setecna accetta
  i comandi via `putmprop`.

## Test
I test usano [pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component)
(Home Assistant 2026.2.3) e un'istantanea reale di `getres` in `tests/fixtures/getres.json`:
decodifica dei valori, curve dei circuiti, orologi e calendario, client s5a.eu e setup
completo dell'integrazione con il portale simulato (nessuna connessione reale).

```bash
uv venv .venv --python 3.13
uv pip install --python .venv --no-deps -r requirements_test.txt
.venv/bin/python -m pytest -q        # Windows: .venv\Scripts\python.exe -m pytest -q -p no:logging
```

Su **Windows** Home Assistant importa moduli che esistono solo su Linux (`fcntl`, `resource`)
e `lru-dict`, che richiede un compilatore C. In `tests/stubs` ci sono dei sostituti minimi:
vanno resi visibili prima che pytest carichi il plugin, con un file `.pth` nella venv
(`--no-deps` serve proprio a non compilare `lru-dict`):

```powershell
(Resolve-Path tests\stubs).Path | Out-File -Encoding ascii .venv\Lib\site-packages\setecna_test_stubs.pth
```
