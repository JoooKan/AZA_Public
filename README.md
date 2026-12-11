<p align="center"><img src="docs/logo.png" width="96" alt="AZA logo"></p>

# AZ AUTOMATE — AI order intake for food distributors

**AZ AUTOMATE (AZA)** is my own software product for food wholesalers and distributors that work with the
**Wapro Mag (WF-MAG)** ERP. It takes customer orders that arrive by email in any format (PDF, scanned PDF, Excel,
plain text), reads them with an LLM, checks them against the product catalog and gets them into the ERP without
anyone retyping them.

AZA has been in daily production use at its first client, a food distributor in Warsaw, since October 2026. Almost every
emailed order there now goes through the program. Only orders written as free-text changes ("add / remove /
replace…") are still entered by hand. AZA is now being turned from a single-client deployment into a product sold
under licence.

The technology itself is not the hard part. The hard part is the domain logic: how distributors, retail chains, EDI
and Wapro actually work, and all the edge cases of real orders.

> This is the public showcase version of AZA. Client data is not included: all names, EANs, tax IDs and orders in
> the screenshots and tests are synthetic. The user interface and code comments are in Polish because the product
> is built for the Polish market.

![Order queue](docs/okno_kolejka.png)

---

## The problem

A typical distributor gets orders by email from dozens of customers, each in their own format: retail-chain PDFs,
scanned forms, Excel sheets, exports from shop systems, or a few lines typed in the email body. Office staff retype
every line into the ERP by hand. That is slow, error-prone (wrong product, cartons vs. units, missed lines) and it
does not scale.

## What AZA does

```mermaid
flowchart LR
    A[Email in Outlook folder] --> B[Read attachment or email body<br/>PDF · scan · Excel · ODS · TXT/CSV]
    B --> C[LLM extraction<br/>structured output]
    C --> D[Independent second read<br/>in background]
    C --> E[Validation<br/>EAN · catalog · blocked items<br/>totals · anomalies]
    D --> E
    E --> F[Order queue<br/>human reviews]
    F --> G[Collector file for Wapro]
    F --> H[Full order as EDI XML<br/>EDInet format for import robot]
```

**1. Orders → ERP**
- Watches an Outlook folder (or IMAP, or a disk folder). Staff just drag an email there.
- Extracts orders from PDFs (including scans), Excel / ODS / XLS, TXT / CSV and plain email text through the Claude API
  with strict JSON-schema tool output.
- **Every order is read twice, independently.** The two results are compared line by line. Any difference (missing line,
  different quantity) is shown to the user as a warning. An empty result counts as an error, never as "checked".
- **Totals check:** "total" lines printed in the document are classified (cartons / units / weight / value) and compared
  with the sum of the extracted lines. This catches lines the model skipped.
- **Catalog matching:** by EAN first, then by learned customer-specific mappings. Automatic fuzzy matching is used only when
  **all** conditions hold (same weight or volume, same pack size, score ≥ 0.35, margin ≥ 0.1 over the runner-up).
  A mapping is saved only after a person confirms it.
- Handles real-world edge cases: blocked or replaced products (for example a new version with a deposit), weighed goods,
  one email with several delivery points (split into separate orders), cartons mixed with units, duplicate attachments
  (the same document as PDF and XLSX is detected without calling the API).
- Two ways into Wapro:
  - a **collector file**, which staff load with one key;
  - a **complete order as EDI XML** (EDInet *Document-Order*), whose structure matches real EDInet files
    from several retail chains.
- **"Nowe zamówienie":** orders received by phone can be typed in the app (drafts, step-by-step form) and sent as XML.

**2. Product specification sheets**
Retail chains send their own Excel templates and ask for product data. AZA fills them in from the distributor's own
product master file. For an unknown template, the LLM proposes which column maps to which field. The code validates
that mapping and writes every value itself, so numbers and codes never come from the model. The finished file goes
back as an Outlook reply draft.

**3. AZA Magazyn: picking orders with a phone (pilot)**
A PWA served by AZA itself over the client's Wi-Fi (stdlib HTTPS server, its own certificate authority):
- warehouse staff scan items with the phone camera or a hardware scanner;
- the app parses **GS1-128 / DataMatrix** codes (batch, expiry date, quantity, SSCC);
- it checks each customer's minimum shelf life, records batches, pallets (EUR / CHEP), shortages and substitutions;
- it works offline and resends without duplicates;
- at the end it produces the collector file for the delivery note (WZ) and a picking report.

**4. Reports**
An event log in SQLite, daily and weekly reports, and demand analytics:
- products: ABC / Pareto, trends;
- customers: ordering rhythm from the median interval, "late" customers, regular items missing from the latest order.

All of it can be exported to Excel, CSV or HTML.

![Order detail](docs/okno_zamowienie.png)

## Design principles

- **The program never invents data.** EANs, quantities, customers, dates, batches and prices come from documents or
  from a person. When in doubt, a person decides.
- **No writing into the ERP database and no UI automation** (no simulated clicks or keystrokes in Wapro). Integration
  goes only through the import formats Wapro supports. This is safe and easy to roll back.
- **The LLM only reads; the code decides.** Model output is checked with deterministic rules (checksums, catalog, totals,
  a second independent read).
- **Graceful failure:** clear handling of API errors (no credit, invalid key, 429/529, network). The manual path always
  keeps working.

## Architecture

Around 13,600 lines in 30 Python modules (private repository) plus the phone page in vanilla JavaScript. Modules depend on each other
in one direction only:

`wspolne` ← `ai`, `kartoteka` ← `dziennik` ← `kontrola` ← `odczyt`, `kolejka` ← `poczta` ← `okno` ← `zamowienia`

| Module | Responsibility |
|---|---|
| `zamowienia.py` | Entry point and CLI commands |
| `okno.py`, `nowe.py`, `edytor.py` | Tkinter UI: queue, order card, order editor, new-order form |
| `poczta.py` | Mail sources: Outlook (COM), IMAP, folder |
| `odczyt.py`, `duplikaty.py` | Document reading (PDF, scans, spreadsheets, text), duplicate detection |
| `ai.py` | Single place for Claude API calls: schemas, retries, cancellation, error types |
| `kontrola.py` | Second independent read, comparison, totals check |
| `kartoteka.py`, `kontrahenci.py` | Product and customer catalogs from ERP exports, matching, collector file |
| `wapro_xml.py` | EDI XML (EDInet Document-Order) generation and file states |
| `kolejka.py`, `dziennik.py`, `statystyki.py`, `raporty_okno.py` | Queue, SQLite log, reports and demand analytics |
| `karty.py`, `karty_okno.py`, `profile/` | Product specification sheets for retail-chain templates |
| `magazyn/` | Warehouse picking PWA: GS1 parser, picking model, HTTPS server, certificates, phone UI |

## Quality and tests

AZA is covered by headless test suites that run on synthetic data. They live in the private repository, and all of them
must pass before every release:

| Suite | Checks |
|---|---|
| EDI XML, delivery dates, customer matching | 67 |
| Warehouse picking model: batches, pallets, delivery notes | 59 |
| GS1-128 / EAN parsing and check digits | 26 |
| Comparing two reads, totals checks, regression on sample orders | 7+ |

On top of that I run GUI tests and a phone-page test in headless Chromium.

## Code sample

AZA is proprietary, so this repository holds only one self-contained module as a code sample:
[`samples/magazyn/gs1.py`](samples/magazyn/gs1.py), the parser for GS1-128 / DataMatrix / EAN barcodes used by the
warehouse app (GTIN, batch, expiry date, quantity, SSCC, check digits, FNC1 handling for different scanners), together
with its tests.

```bash
python samples/magazyn/testy_gs1.py     # RAZEM: 26 z 26 OK
```

## Tech stack

Python 3.12 · Tkinter · Claude API (Anthropic SDK, tool use / JSON schema) · openpyxl, xlrd, pypdf, pypdfium2 ·
SQLite · Outlook COM (pywin32) · IMAP · stdlib `http.server` + `ssl` · `cryptography` (own CA) · PWA (Service Worker,
BarcodeDetector, ZXing fallback) · GS1 standards · EDI (EDInet).

I build AZA with an AI coding assistant (Claude Code). The problem analysis, business rules, product design, testing
on real orders and rollout at the client are mine.

## Demo and licensing

AZA runs on Windows next to Outlook and Wapro Mag and uses the Claude API. Each deployment is configured for the
client's catalog, customers and processes. For a demo or a licence, contact me through my GitHub profile.

<p align="center"><img src="docs/start_anim_magazyn.gif" alt="AZA start screen"></p>

---

**Author:** Artsiom Zhuk (Artem) · Warsaw

© 2026 Artsiom Zhuk. All rights reserved. AZ AUTOMATE is proprietary software. This repository is published for
review only. No licence is granted to use, copy, modify or distribute the code. For a commercial licence or a demo,
contact me through my GitHub profile.

### Po polsku (w skrócie)

AZ AUTOMATE to mój program dla dystrybutorów żywności pracujących na Wapro Mag. Czyta zamówienia klientów przychodzące mailem (PDF, skany, Excel, tekst) przy pomocy AI.
Sprawdza je drugim niezależnym odczytem, porównuje sumy i dopasowuje towary do kartoteki. Potem przekazuje je do Wapro
Mag jako plik kolektora albo pełne zamówienie EDI XML, bez przepisywania ręcznie. Do tego dochodzą karty produktów dla
sieci handlowych, zbieranie zamówień telefonem (GS1, partie, terminy) i raporty popytu. Program działa codziennie u pierwszego
klienta od października 2026 i jest przygotowywany do sprzedaży licencji. Dane na zrzutach i w testach są fikcyjne.
