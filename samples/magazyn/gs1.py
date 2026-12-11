#!/usr/bin/env python3
"""
magazyn/gs1.py — Rozbiór kodów kreskowych do zbierania zamówień: zwykły EAN-13 / EAN-8 / UPC-A / ITF-14
oraz GS1-128 i GS1 DataMatrix z identyfikatorami zastosowania (AI):
  (00) SSCC palety — tylko zapamiętujemy,   (01) / (02) GTIN towaru (EAN),   (10) partia,
  (15) najlepiej spożyć przed, (17) termin ważności — RRMMDD, dzień 00 = ostatni dzień miesiąca,
  (37) liczba sztuk w opakowaniu.
Pola o zmiennej długości kończy znak FNC1 (GS, \\x1d) albo koniec kodu. Przyjmujemy też zapis z nawiasami
«(01)…(10)…», przedrostek symbologii skanera («]C1», «]d2», «]Q3», «]e0») i własny znak zamiast GS z czytnika,
który nie umie wysłać GS ([magazyn] separator_gs1). Nic tu nie zgadujemy: czego nie da się rozebrać — błąd.
Część programu AZ AUTOMATE.
"""
import calendar
import re
from datetime import date

GS = "\x1d"

# AI o stałej długości danych: AI -> długość danych. Wszystkie pozostałe znane AI — zmienna długość (do FNC1).
FIXED = {"00": 18, "01": 14, "02": 14, "03": 14, "04": 16, "11": 6, "12": 6, "13": 6, "14": 6, "15": 6, "16": 6, "17": 6,
         "18": 6, "19": 6, "20": 2, "410": 13, "411": 13, "412": 13, "413": 13, "414": 13, "415": 13, "416": 13, "417": 13,
         "7003": 10}
VARIABLE = {"10": 20, "21": 20, "22": 20, "235": 28, "240": 30, "241": 30, "242": 6, "250": 30, "251": 30, "30": 8, "37": 8,
            "400": 30, "401": 30, "402": 17, "403": 30, "420": 20, "421": 12, "422": 3, "7001": 13, "7002": 30,
            "90": 30, "91": 90, "92": 90, "93": 90, "94": 90, "95": 90, "96": 90, "97": 90, "98": 90, "99": 90}
DATES = ("11", "12", "13", "15", "16", "17")
AIM = re.compile(r"^\][A-Za-z][0-9A-Za-z]")


class GS1Error(ValueError):
    pass


def check_digit_ok(code: str) -> bool:
    """Cyfra kontrolna GTIN / EAN / SSCC (mod 10)."""
    if not code.isdigit() or len(code) < 8:
        return False
    body = [int(c) for c in code[:-1]][::-1]
    return (10 - sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(body)) % 10) % 10 == int(code[-1])


def gs1_date(s: str):
    """RRMMDD -> data. Dzień 00 = ostatni dzień miesiąca. Wiek: okno ±50 lat od dziś (reguła GS1, uproszczona)."""
    if not re.fullmatch(r"\d{6}", s or ""):
        raise GS1Error(f"zła data «{s}»")
    yy, mm, dd = int(s[:2]), int(s[2:4]), int(s[4:])
    year = 2000 + yy
    if year - date.today().year > 50:
        year -= 100
    if not 1 <= mm <= 12:
        raise GS1Error(f"zły miesiąc w dacie «{s}»")
    if dd == 0:
        dd = calendar.monthrange(year, mm)[1]
    try:
        return date(year, mm, dd)
    except ValueError:
        raise GS1Error(f"zła data «{s}»")


def ai_at(s: str, i: int):
    """Jaki AI zaczyna się w miejscu i: (AI, długość stała albo None, max długość zmiennej)."""
    for n in (2, 3, 4):
        ai = s[i:i + n]
        if ai in FIXED:
            return ai, FIXED[ai], None
        if ai in VARIABLE:
            return ai, None, VARIABLE[ai]
    four = s[i:i + 4]
    if re.fullmatch(r"3[1-6]\d\d", four):          # 310n–369n: miary (waga, wymiary) — 6 cyfr
        return four, 6, None
    return None, None, None


def split_ai(s: str) -> list:
    """Kod bez nawiasów -> lista (AI, wartość)."""
    out, i = [], 0
    while i < len(s):
        if s[i] == GS:
            i += 1
            continue
        ai, fixed, maxlen = ai_at(s, i)
        if ai is None:
            raise GS1Error(f"nieznany identyfikator w kodzie w miejscu {i + 1}: «{s[i:i + 4]}…»")
        i += len(ai)
        if fixed is not None:
            val = s[i:i + fixed]
            if len(val) != fixed:
                raise GS1Error(f"za krótkie pole ({ai}): «{val}»")
            i += fixed
            if i < len(s) and s[i] == GS:          # niektóre drukarki stawiają FNC1 także po polu stałym
                i += 1
        else:
            end = s.find(GS, i)
            end = len(s) if end < 0 else end
            val = s[i:end]
            if not val or len(val) > maxlen:
                raise GS1Error(f"zła długość pola ({ai}): «{val[:30]}»")
            i = end + 1
        out.append((ai, val))
    return out


def split_brackets(s: str) -> list:
    parts = re.findall(r"\((\d{2,4})\)([^()]*)", s)
    if not parts or "".join(f"({a}){v}" for a, v in parts) != s:
        raise GS1Error("zły zapis z nawiasami")
    return [(a, v.replace(GS, "")) for a, v in parts]


def gtin_to_ean(gtin: str) -> str:
    """GTIN-14 -> EAN-13 / EAN-8, jeśli to kod sztuki (zera z przodu); kod opakowania zbiorczego (cyfra 1–8 z przodu)
    zostaje 14-cyfrowy."""
    g = gtin.lstrip("0")
    if len(gtin) == 14 and gtin[0] == "0":
        return gtin[1:] if not gtin.startswith("000000") else gtin[6:]
    return gtin if len(g) > 8 else g.zfill(8)


def parse(raw: str, separator: str = "") -> dict:
    """Kod z kamery albo czytnika -> {"gtin": EAN/GTIN, "partia", "termin" (date), "najlepiej_przed" (date),
    "ilosc" (int z (37)), "sscc", "gs1": bool, "kod": tekst po oczyszczeniu}. Błąd = GS1Error z opisem po polsku."""
    s = (raw or "").strip("\r\n\t ")
    if separator:
        s = s.replace(separator, GS)
    s = s.replace("\\x1d", GS).replace("<GS>", GS).replace("␝", GS)
    if AIM.match(s):
        s = s[3:]
    s = s.lstrip(GS)
    if not s:
        raise GS1Error("pusty kod")
    res = {"gtin": "", "partia": "", "termin": None, "najlepiej_przed": None, "ilosc": None, "sscc": "", "gs1": False, "kod": s,
           "pola": {}}
    if re.fullmatch(r"\d{8}|\d{12}|\d{13}|\d{14}", s):          # zwykły EAN-8 / UPC-A / EAN-13 / ITF-14 — bez AI
        if not check_digit_ok(s):
            raise GS1Error(f"zła cyfra kontrolna kodu {s}")
        res["gtin"] = gtin_to_ean(s.zfill(14)) if len(s) in (12, 14) else s
        return res
    pairs = split_brackets(s) if s.startswith("(") else split_ai(s)
    res["gs1"] = True
    for ai, val in pairs:
        res["pola"][ai] = val
        if ai in ("01", "02"):
            if not (val.isdigit() and check_digit_ok(val)):
                raise GS1Error(f"zły GTIN ({ai}) {val}")
            if not res["gtin"] or ai == "02":           # (02) = towar w środku — to on idzie do zamówienia
                res["gtin"] = gtin_to_ean(val)
        elif ai == "10":
            res["partia"] = val
        elif ai == "17":
            res["termin"] = gs1_date(val)
        elif ai == "15":
            res["najlepiej_przed"] = gs1_date(val)
        elif ai == "37":
            if not val.isdigit() or int(val) <= 0:
                raise GS1Error(f"zła ilość (37): {val}")
            res["ilosc"] = int(val)
        elif ai == "00":
            if not (val.isdigit() and check_digit_ok(val)):
                raise GS1Error(f"zły SSCC (00) {val}")
            res["sscc"] = val
        elif ai in DATES:
            gs1_date(val)                                # sprawdzenie formatu; inne daty nie są nam potrzebne
    if not res["gtin"] and not res["sscc"]:
        raise GS1Error("w kodzie nie ma numeru towaru (01/02)")
    return res


def expiry(res: dict):
    """Termin do sprawdzania: (17) termin ważności, a gdy go nie ma — (15) najlepiej spożyć przed."""
    return res.get("termin") or res.get("najlepiej_przed")


def same_gtin(a: str, b: str) -> bool:
    """Ten sam kod niezależnie od zer z przodu (EAN-13 vs GTIN-14 z zerem)."""
    a, b = re.sub(r"\D", "", a or "").lstrip("0"), re.sub(r"\D", "", b or "").lstrip("0")
    return bool(a) and a == b
