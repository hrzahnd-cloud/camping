"""
Quittung für eine Vorauszahlung beim Einchecken (Dezember 2026).

Bestätigt den erhaltenen Betrag; die MWST-konforme Rechnung entsteht bei der
Abreise und zieht die Vorauszahlung ab. Format A5, Absender und Logo wie auf
der Rechnung.
"""
from decimal import Decimal
from io import BytesIO

from reportlab.lib.colors import black
from reportlab.lib.pagesizes import A5
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.models.buchung import Buchung
from app.models.reservation import Reservationsanfrage, Zahlung
from app.services import antwortmail as am
from app.services import logo
from app.services.pdf_rechnung import LEISE, LINIE, TIEFSEE, _chf
from app.services.rechnung_aufenthalt import ZAHLUNGSARTEN


def quittung_pdf(db: Session, b: Buchung, z: Zahlung) -> bytes:
    betrieb = am.betriebsangaben(db)
    g = b.hauptgast
    anfrage = db.get(Reservationsanfrage, b.reservationsanfrage_id) if b.reservationsanfrage_id else None
    datum = z.eingegangen_am.date() if z.eingegangen_am else None

    puffer = BytesIO()
    c = canvas.Canvas(puffer, pagesize=A5)
    c.setTitle("Quittung Vorauszahlung")
    breite, hoehe = A5
    rand = 36
    rechts = breite - rand

    y = hoehe - 44
    c.setFillColor(TIEFSEE)
    for i, zeile in enumerate([x for x in (betrieb.get("rechnung_absender") or "Campingverwaltung").split("\n") if x.strip()]):
        c.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 10 if i == 0 else 8.5)
        c.drawString(rand, y, zeile)
        y -= 12
    logo_daten = (logo.lesen(db) or (None,))[0]
    if logo_daten:
        try:
            bild = ImageReader(BytesIO(logo_daten))
            bb, bh = bild.getSize()
            f = min(110 / bb, 70 / bh)
            c.drawImage(bild, rechts - bb * f, hoehe - 30 - bh * f, bb * f, bh * f, mask="auto")
        except Exception:  # defektes Bild: Quittung trotzdem erstellen
            pass

    y = min(y, hoehe - 120) - 24
    c.setFont("Helvetica-Bold", 15)
    c.drawString(rand, y, "Quittung")
    y -= 28

    def zeile(label, wert, fett=False):
        nonlocal y
        c.setFillColor(LEISE)
        c.setFont("Helvetica", 9)
        c.drawString(rand, y, label)
        c.setFillColor(black)
        c.setFont("Helvetica-Bold" if fett else "Helvetica", 11 if fett else 10)
        c.drawString(rand + 110, y, wert)
        y -= 20

    zeile("Erhalten von", f"{g.vorname} {g.nachname}")
    zeile("Betrag", _chf(Decimal(str(z.betrag))), fett=True)
    zeile("Zahlungsart", ZAHLUNGSARTEN.get(z.zahlungsart, z.zahlungsart))
    zeile("Datum", datum.strftime("%d.%m.%Y") if datum else "–")
    zeile("Für", "Aufenthalt " + f"{b.von.strftime('%d.%m.%Y')} – {b.bis.strftime('%d.%m.%Y')} ({(b.bis - b.von).days} Nächte)")
    if anfrage and anfrage.nummer:
        zeile("Reservation", anfrage.nummer)

    y -= 6
    c.setStrokeColor(LINIE)
    c.line(rand, y, rechts, y)
    y -= 18
    c.setFillColor(LEISE)
    c.setFont("Helvetica", 8.5)
    for text in ("Vorauszahlung inkl. MWST und Taxen. Die Rechnung folgt bei der Abreise;",
                 "die Vorauszahlung wird darauf abgezogen. Vielen Dank!"):
        c.drawString(rand, y, text)
        y -= 12
    if betrieb.get("mwst_nummer"):
        c.drawString(rand, y, betrieb["mwst_nummer"])
    c.showPage()
    c.save()
    return puffer.getvalue()
