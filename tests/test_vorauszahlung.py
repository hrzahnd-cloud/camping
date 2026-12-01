"""Tests: Vorauszahlung beim Einchecken – Gast bleibt auf dem Platz, Rechnung zieht ab, Rückerstattung."""
from datetime import date
from decimal import Decimal

import pytest

from app.models.reservation import Zahlung
from app.seed import grunddaten_einspielen
from app.services import auswertung as aw
from tests.test_rechnungen import _aufenthalt

# 30.6.–2.7.: Camper, 2 E, 1 K → Total 87.40 (siehe test_rechnungen)


@pytest.fixture
def grunddaten(db):
    grunddaten_einspielen(db)
    db.commit()


def test_vorauszahlung_gedeckt_rechnung_sofort_bezahlt(client, db, grunddaten):
    bid = _aufenthalt(db, status="eingecheckt")
    r = client.post(f"/aufenthalte/{bid}/vorauszahlungen", json={"betrag": "87.40", "zahlungsart": "bar", "datum": "2026-06-30"})
    assert r.status_code == 201, r.text
    auf = r.json()
    assert auf["status"] == "eingecheckt" and auf["vorauszahlung"] == "87.40" and not auf["hat_rechnung"]
    assert [(v["betrag"], v["zahlungsart"], v["datum"]) for v in auf["vorauszahlungen"]] == [("87.40", "bar", "2026-06-30")]
    # bleibt änderbar und in Liste/Belegung sichtbar
    assert client.patch(f"/aufenthalte/{bid}", json={"platz": "7"}).status_code == 200
    liste = client.get("/aufenthalte?status=eingecheckt").json()
    assert liste[0]["vorauszahlung"] == "87.40"
    bel = client.get("/belegung?von=2026-06-30&bis=2026-07-01").json()
    assert [e["vorausbezahlt"] for e in bel["eintraege"] if e["art"] == "aufenthalt"] == ["87.40"]
    # Quittung
    zid = auf["vorauszahlungen"][0]["id"]
    q = client.get(f"/aufenthalte/{bid}/vorauszahlungen/{zid}/quittung")
    assert q.status_code == 200 and q.content.startswith(b"%PDF")
    # Abreise, Rechnung ohne Zahlungsart: gedeckt → bezahlt, keine weitere Zahlung
    assert client.post(f"/aufenthalte/{bid}/abreise", json={"datum": "2026-07-02"}).status_code == 200
    d = client.post(f"/rechnungen/aus-aufenthalt/{bid}", json={}).json()
    assert (d["gesamtbetrag"], d["vorauszahlung"], d["restbetrag"], d["status"]) == ("87.40", "87.40", "0.00", "bezahlt")
    assert db.query(Zahlung).filter_by(bezug_typ="rechnung").count() == 0
    assert client.get(f"/rechnungen/{d['id']}/pdf").content.startswith(b"%PDF")
    # verrechnet: nicht mehr entfernbar
    assert client.delete(f"/aufenthalte/{bid}/vorauszahlungen/{zid}").status_code == 400
    # Auswertung: am Zahlungstag vereinnahmt, nicht mehr vorläufig
    z = [x for x in aw.zahlungen_im_jahr(db, 2026) if x["art"] == "vorauszahlung"]
    assert len(z) == 1 and z[0]["datum"] == date(2026, 6, 30) and not z[0]["vorlaeufig"] and z[0]["rechnung"] == d["nummer"]


def test_verlaengert_nachzahlung_und_frueher_weg_rueckerstattung(client, db, grunddaten):
    # Nachzahlung: Vorauszahlung deckt nicht alles
    bid = _aufenthalt(db, status="eingecheckt")
    client.post(f"/aufenthalte/{bid}/vorauszahlungen", json={"betrag": "60", "zahlungsart": "twint"})
    client.post(f"/aufenthalte/{bid}/abreise", json={"datum": "2026-07-02"})
    d = client.post(f"/rechnungen/aus-aufenthalt/{bid}", json={}).json()
    assert (d["restbetrag"], d["status"]) == ("27.40", "offen")
    d = client.post(f"/rechnungen/{d['id']}/bezahlt", json={"zahlungsart": "bar"}).json()
    assert d["status"] == "bezahlt"

    # Rückerstattung: mehr bezahlt als die Schlussrechnung
    bid2 = _aufenthalt(db, status="eingecheckt")
    client.post(f"/aufenthalte/{bid2}/vorauszahlungen", json={"betrag": "100", "zahlungsart": "bar"})
    client.post(f"/aufenthalte/{bid2}/abreise", json={"datum": "2026-07-02"})
    d2 = client.post(f"/rechnungen/aus-aufenthalt/{bid2}", json={}).json()
    assert (d2["restbetrag"], d2["status"]) == ("-12.60", "offen")
    d2 = client.post(f"/rechnungen/{d2['id']}/bezahlt", json={"zahlungsart": "bar"}).json()
    assert d2["status"] == "bezahlt"
    rueck = db.query(Zahlung).filter(Zahlung.betrag < 0).one()
    assert Decimal(str(rueck.betrag)) == Decimal("-12.60") and rueck.referenz.startswith("Rückerstattung")
    assert client.get(f"/rechnungen/{d2['id']}/pdf").status_code == 200


def test_vorauszahlung_entfernen_und_pruefungen(client, db, grunddaten):
    bid = _aufenthalt(db, status="eingecheckt")
    assert client.post(f"/aufenthalte/{bid}/vorauszahlungen", json={"betrag": "0", "zahlungsart": "bar"}).status_code == 422
    assert client.post(f"/aufenthalte/{bid}/vorauszahlungen", json={"betrag": "10", "zahlungsart": "karte"}).status_code == 400
    auf = client.post(f"/aufenthalte/{bid}/vorauszahlungen", json={"betrag": "10", "zahlungsart": "bar"}).json()
    # Aufenthalt mit Vorauszahlung nicht löschbar
    assert client.delete(f"/aufenthalte/{bid}").status_code == 400
    zid = auf["vorauszahlungen"][0]["id"]
    auf = client.delete(f"/aufenthalte/{bid}/vorauszahlungen/{zid}").json()
    assert auf["vorauszahlung"] == "0.00" and auf["vorauszahlungen"] == []
    assert client.delete(f"/aufenthalte/{bid}").status_code == 204
