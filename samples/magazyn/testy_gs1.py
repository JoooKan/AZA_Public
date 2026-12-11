#!/usr/bin/env python3
"""
magazyn/testy_gs1.py — testy rozbioru kodów GS1 (bez okna, bez sieci). Uruchomienie: py magazyn\\testy_gs1.py
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from magazyn.gs1 import GS, GS1Error, check_digit_ok, expiry, gs1_date, parse, same_gtin  # noqa: E402

R = []


def ok(name, cond, extra=""):
    R.append(bool(cond))
    print(("  ok: " if cond else "  BŁĄD: ") + name + (f"  [{extra}]" if extra and not cond else ""))


def raises(fn):
    try:
        fn()
    except GS1Error:
        return True
    return False


def with_cd(body: str) -> str:
    """Dopisuje cyfrę kontrolną (mod 10)."""
    d = [int(c) for c in body][::-1]
    return body + str((10 - sum(x * (3 if i % 2 == 0 else 1) for i, x in enumerate(d)) % 10) % 10)


EAN = "8033501842321"                     # Anchois w oleju 150g (karta dostawcy)
BOX = "08033501842680"                    # kod zbiorczy z tej samej karty — 14 cyfr z zerem z przodu
CASE = with_cd("1803350184232")           # GTIN-14 kartonu (cyfra 1 z przodu)
SSCC = with_cd("15901234000000001")

print("Kody bez AI")
r = parse(EAN)
ok("EAN-13: towar, bez partii i terminu", r["gtin"] == EAN and not r["gs1"] and r["partia"] == "" and r["termin"] is None)
ok("EAN-8", parse("96385074")["gtin"] == "96385074")
ok("UPC-A (12 cyfr) -> EAN-13 z zerem", parse("036000291452")["gtin"] == "0036000291452")
ok("ITF-14 z zerem z przodu = EAN-13 sztuki", parse("0" + EAN)["gtin"] == EAN)
ok("ITF-14 kartonu zostaje 14-cyfrowy", parse(CASE)["gtin"] == CASE)
ok("zła cyfra kontrolna = błąd", raises(lambda: parse("8033501842322")))
ok("pusty kod = błąd", raises(lambda: parse("   ")))

print("GS1-128 / DataMatrix")
r = parse(f"01{'0' + EAN}17270312" + f"10A123")
ok("(01)(17)(10): GTIN -> EAN-13, termin, partia na końcu bez FNC1", r["gtin"] == EAN and r["termin"] == date(2027, 3, 12) and r["partia"] == "A123", r)
r = parse(f"01{'0' + EAN}10A123{GS}17270312")
ok("partia przed terminem, rozdzielona FNC1", r["partia"] == "A123" and r["termin"] == date(2027, 3, 12), r)
r = parse(f"10L-77/B{GS}01{'0' + EAN}15270400")
ok("partia na początku; (15) z dniem 00 = ostatni dzień miesiąca", r["partia"] == "L-77/B" and r["najlepiej_przed"] == date(2027, 4, 30)
   and expiry(r) == date(2027, 4, 30), r)
ok("dzień 00 w lutym roku przestępnego", gs1_date("280200") == date(2028, 2, 29))
r = parse(f"]C101{'0' + EAN}17270312{GS}")
ok("przedrostek skanera ]C1 i FNC1 na końcu", r["gtin"] == EAN and r["termin"] == date(2027, 3, 12))
r = parse(f"]d201{'0' + EAN}10ABC")
ok("przedrostek DataMatrix ]d2", r["gtin"] == EAN and r["partia"] == "ABC")
r = parse(f"(01){'0' + EAN}(17)270312(10)A123")
ok("zapis z nawiasami", r["gtin"] == EAN and r["partia"] == "A123" and r["termin"] == date(2027, 3, 12))
r = parse(f"00{SSCC}02{'0' + EAN}3724{GS}10X9")
ok("paleta: (00) SSCC zapamiętany, (02) towar w środku, (37) = 24 szt.", r["sscc"] == SSCC and r["gtin"] == EAN and r["ilosc"] == 24
   and r["partia"] == "X9", r)
r = parse(f"01{CASE}3712{GS}17270101")
ok("karton z (37): GTIN kartonu + ilość", r["gtin"] == CASE and r["ilosc"] == 12 and r["termin"] == date(2027, 1, 1))
r = parse(f"01{'0' + EAN}310300025010Q1")
ok("pole wagi (3103) o stałej długości nie psuje partii", r["partia"] == "Q1", r)
r = parse(f"01{'0' + EAN}17270312~10A1", separator="~")
ok("własny separator z czytnika ([magazyn] separator_gs1)", r["partia"] == "A1" and r["termin"] == date(2027, 3, 12))
r = parse(f"01{'0' + EAN}17270312\\x1d10A1")
ok("czytnik wysyła «\\x1d» jako tekst", r["partia"] == "A1")
ok("zły GTIN w (01) = błąd", raises(lambda: parse(f"01{'0' + EAN[:-1]}917270312")))
ok("zła data (13. miesiąc) = błąd", raises(lambda: parse(f"01{'0' + EAN}17271312")))
ok("nieznany identyfikator = błąd", raises(lambda: parse(f"01{'0' + EAN}8899")))
ok("za długa partia (> 20 znaków) = błąd", raises(lambda: parse(f"01{'0' + EAN}10" + "X" * 21)))
ok("kod bez towaru = błąd", raises(lambda: parse("17270312")))
ok("ten sam GTIN z zerami i bez", same_gtin(BOX, BOX.lstrip("0")) and same_gtin("0" + EAN, EAN) and not same_gtin(EAN, BOX))
ok("cyfra kontrolna SSCC", check_digit_ok(SSCC))

print(f"\nRAZEM: {sum(R)} z {len(R)} OK")
sys.exit(0 if all(R) else 1)
