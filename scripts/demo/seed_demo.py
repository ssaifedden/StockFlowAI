"""Seed a realistic, fictional company through the public API gateway.

Usage (from the repository root, stack running, after a data reset):

    python scripts/demo/seed_demo.py                    # Zellige Tech (IT distributor)
    python scripts/demo/seed_demo.py --profile atlas    # Atlas Hygiène & Emballage (second company)
    python scripts/demo/seed_demo.py --story-only       # only add today's large orders (AI story)

What it does
------------
1. Signs in as the three demo accounts created by ``seed_demo_company``
   (admin approves and voids, manager buys and sells, employee runs the
   warehouse), so the audit trail shows who did what.
2. Creates the master data (warehouses, categories, products, customers,
   suppliers) and replays ~90 days of activity *in date order* through the
   real APIs: opening stock, purchase orders, goods receipts, sales orders,
   invoices, payments, transfers, a stock count, a supplier return and
   uploaded documents. Every business rule, saga, outbox event, reporting
   projection and audit record is therefore produced by the services
   themselves.
3. The APIs stamp records with the current time, so each action is timed and
   its wall-clock window is mapped to the simulated business date. A small
   generic script then runs in every service container and moves each
   timestamp written during a window to that window's business date
   (``backdate`` step). Business dates that are plain dates (invoice issue
   and due dates) are set explicitly.

Everything (names, ICE numbers, addresses, e-mails on the reserved ``.test``
domain, barcodes) is invented. Passwords are read from the credentials file
and never printed.
"""
from __future__ import annotations

import argparse
import base64
import http.client
import json
import random
import subprocess
import textwrap
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# CI passes the variables in the environment instead of a .env file.
COMPOSE = (["docker", "compose"] + (["--env-file", str(ROOT / ".env")] if (ROOT / ".env").exists() else [])
           + ["-f", str(ROOT / "infra" / "docker-compose.microservices.yml")])
MOROCCO = timezone(timedelta(hours=1))
TODAY = datetime.now(MOROCCO).date()
START = TODAY - timedelta(days=90)
RNG = random.Random(20260907)

# --------------------------------------------------------------------------
# Master data (all fictional)
# --------------------------------------------------------------------------
WAREHOUSES = [
    ("CENTRAL", "Dépôt central – Bouskoura", "Lot 47, Zone industrielle Ouled Saleh, Bouskoura", True),
    ("RABAT", "Agence Rabat – Hay Riad", "Avenue Annakhil, Hay Riad, Rabat", False),
    ("MARRAKECH", "Agence Marrakech – Guéliz", "Rue de la Liberté, Guéliz, Marrakech", False),
]

CATEGORIES = {
    "LAP": ("Ordinateurs portables", "Portables professionnels et ultrabooks."),
    "DSK": ("Ordinateurs de bureau", "Mini-tours, tout-en-un et stations de travail."),
    "MON": ("Écrans", "Moniteurs bureautiques et professionnels."),
    "PRN": ("Impression et consommables", "Imprimantes, toners et papier."),
    "NET": ("Réseau", "Switchs, routeurs, Wi-Fi et câblage."),
    "ACC": ("Accessoires", "Périphériques et accessoires de poste de travail."),
    "STO": ("Stockage et énergie", "Disques, SSD et onduleurs."),
}

# sku, category, name, unit, purchase, selling, target central stock, typical order qty (min, max), demand weight, supplier
PRODUCTS = [
    ("ZT-LAP-001", "LAP", 'Portable professionnel 14" Core i5 / 16 Go / 512 Go SSD', "unité", 6900, 8490, 30, (1, 6), 9, "MID"),
    ("ZT-LAP-002", "LAP", 'Portable 15,6" Ryzen 7 / 16 Go / 1 To SSD', "unité", 7800, 9590, 20, (1, 4), 6, "MID"),
    ("ZT-LAP-003", "LAP", 'Ultrabook 13" Core i7 / 32 Go / 1 To SSD', "unité", 11800, 14290, 10, (1, 2), 3, "MID"),
    ("ZT-DSK-001", "DSK", "PC bureau mini-tour Core i5 / 8 Go / 256 Go SSD", "unité", 4300, 5390, 25, (2, 8), 6, "MID"),
    ("ZT-DSK-002", "DSK", "Station de travail Core i9 / 64 Go / carte graphique pro", "unité", 21500, 26900, 4, (1, 1), 1, "ETI"),
    ("ZT-DSK-003", "DSK", 'PC tout-en-un 24" Core i5 / 16 Go', "unité", 6800, 8290, 12, (1, 4), 3, "ETI"),
    ("ZT-MON-024", "MON", 'Écran 24" IPS Full HD', "unité", 1050, 1390, 50, (2, 10), 9, "MID"),
    ("ZT-MON-027", "MON", 'Écran 27" QHD USB-C', "unité", 2350, 2990, 20, (1, 5), 5, "MID"),
    ("ZT-MON-034", "MON", 'Écran incurvé 34" UltraWide', "unité", 3900, 4890, 8, (1, 2), 2, "ETI"),
    ("ZT-PRN-001", "PRN", "Imprimante laser monochrome A4 réseau", "unité", 1450, 1890, 15, (1, 3), 4, "OCP"),
    ("ZT-PRN-002", "PRN", "Imprimante multifonction couleur A4", "unité", 3200, 3990, 8, (1, 2), 2, "OCP"),
    ("ZT-TON-001", "PRN", "Toner noir haute capacité (6 000 pages)", "pièce", 420, 590, 80, (2, 12), 7, "OCP"),
    ("ZT-PAP-001", "PRN", "Papier A4 80 g – carton de 5 ramettes", "carton", 175, 229, 150, (5, 30), 8, "OCP"),
    ("ZT-NET-001", "NET", "Switch 24 ports Gigabit manageable", "unité", 2100, 2690, 12, (1, 3), 3, "RCN"),
    ("ZT-NET-002", "NET", "Routeur Wi-Fi 6 bi-bande", "unité", 890, 1190, 20, (1, 4), 4, "RCN"),
    ("ZT-NET-003", "NET", "Câble réseau Cat6 – bobine de 305 m", "bobine", 950, 1290, 15, (1, 3), 3, "RCN"),
    ("ZT-NET-004", "NET", "Point d'accès Wi-Fi 6 plafonnier", "unité", 1150, 1490, 20, (2, 6), 3, "RCN"),
    ("ZT-ACC-001", "ACC", "Ensemble clavier + souris sans fil AZERTY", "unité", 210, 299, 80, (3, 15), 8, "OCP"),
    ("ZT-ACC-002", "ACC", "Casque USB avec micro antibruit", "unité", 260, 369, 50, (2, 10), 5, "OCP"),
    ("ZT-ACC-003", "ACC", "Webcam Full HD 1080p", "unité", 330, 449, 40, (2, 8), 4, "OCP"),
    ("ZT-ACC-004", "ACC", "Station d'accueil USB-C 9 ports", "unité", 890, 1190, 25, (1, 6), 4, "ETI"),
    ("ZT-ACC-005", "ACC", 'Sac à dos pour portable 15,6"', "unité", 180, 259, 40, (2, 10), 4, "OCP"),
    ("ZT-STO-001", "STO", "SSD externe 1 To USB-C", "unité", 690, 899, 30, (1, 5), 4, "MID"),
    ("ZT-STO-002", "STO", "Disque dur NAS 4 To", "unité", 1050, 1390, 20, (2, 4), 2, "ETI"),
    ("ZT-UPS-001", "STO", "Onduleur 1500 VA line-interactive", "unité", 1350, 1790, 15, (1, 4), 3, "ETI"),
]

# code, name, email, phone, address, ice, credit limit, payment terms (days), late-payer factor
CUSTOMERS = [
    ("C01", "Cabinet Fiduciaire Oumnia Conseil", "comptabilite@oumnia-conseil.test", "+212522301144",
     "45 boulevard d'Anfa, Casablanca", "001562870000045", 60000, 30, 1.0),
    ("C02", "École Privée Les Orangers", "intendance@les-orangers.test", "+212537712290",
     "12 rue Oued Ziz, Agdal, Rabat", "002118340000078", 90000, 60, 1.3),
    ("C03", "Clinique Dentaire Anfa Smile", "direction@anfa-smile.test", "+212522948812",
     "Résidence Al Mawj, boulevard de la Corniche, Casablanca", "001983650000012", 40000, 30, 0.8),
    ("C04", "Groupe Scolaire Ibn Battouta", "achats@gs-ibnbattouta.test", "+212539334470",
     "Route de Tétouan, Tanger", "002764190000033", 120000, 60, 1.5),
    ("C05", "Hôtel Riad Tamesna", "admin@riad-tamesna.test", "+212524385501",
     "Derb Lalla Azzouna, Médina, Marrakech", "001447820000091", 50000, 30, 1.1),
    ("C06", "BET Oued Sebou Ingénierie", "contact@sebou-ingenierie.test", "+212537378820",
     "Avenue Mohammed V, Kénitra", "002390510000057", 80000, 45, 1.0),
    ("C07", "Souss Express Logistique", "it@souss-express.test", "+212528229314",
     "Zone industrielle Tassila, Agadir", "001876430000026", 70000, 45, 1.2),
    ("C08", "Pharmacie Al Kawtar", "pharmacie@alkawtar.test", "+212535640918",
     "Avenue des FAR, Ville nouvelle, Fès", "002905770000084", 25000, 30, 0.9),
    ("C09", "NovaData Maroc", "ops@novadata-maroc.test", "+212522870455",
     "Technopark, route de Nouaceur, Casablanca", "002631280000019", 60000, 30, 0.7),
    ("C10", "Cabinet Juridique Al Adl", "secretariat@cabinet-aladl.test", "+212537265503",
     "Avenue Fal Ould Oumeir, Agdal, Rabat", "001738940000062", 30000, 30, 1.0),
]

# code, name, email, phone, address, ice, lead time (days)
SUPPLIERS = [
    ("MID", "Maghreb IT Distribution", "commandes@maghreb-itd.test", "+212522667010",
     "Parc industriel Sapino, Nouaceur, Casablanca", "001224560000038", 4),
    ("ETI", "EuroTech Import SARL", "orders@eurotech-import.test", "+212539393120",
     "Zone franche Tanger Med, Tanger", "002045670000051", 10),
    ("OCP", "Office Consommables Pro", "ventes@office-conso-pro.test", "+212522445566",
     "Derb Omar, Casablanca", "001657930000027", 2),
    ("RCN", "Réseaux & Câblage du Nord", "devis@rcn-reseaux.test", "+212539945078",
     "Zone industrielle Gzenaya, Tanger", "002281640000044", 6),
]

# Story and document details that depend on the company.
COMPANY_NAME, COMPANY_ICE = "Zellige Tech Distribution SARL", "002847193000061"
RECEIVER = "O. Idrissi"
BANK, BANK_RIB = "Banque Atlantique du Commerce (fictive)", "000 780 0001234567890123 45"
BARCODE_BASE = 2847190
TRANSFER_DESTS = ("RABAT", "MARRAKECH")
COUNT_PICKS = ["ZT-ACC-001", "ZT-ACC-002", "ZT-PAP-001", "ZT-TON-001", "ZT-MON-024", "ZT-ACC-005"]
COUNT_VARIANCE = {"ZT-ACC-001": -2, "ZT-PAP-001": -1, "ZT-ACC-005": 1}
RETURN_PREFIX = "ZT-MON"
RETURN_REASON = "Deux unités livrées défectueuses (pixels morts constatés au contrôle qualité)."
# Story for the AI page: the orders to these suppliers stop STORY_DAYS before today, so their products run low.
STORY_SUPPLIERS, STORY_DAYS = ("ETI",), 24
PIPELINE = (("MID", "SUBMITTED"), ("OCP", "DRAFT"), ("RCN", "CANCELLED"))
# A large order that arrives today and takes most of the central stock of a few products, so the AI
# page has stock-out risks to act on: (customer code, note, [(sku, share of the central stock)]).
STORY_ORDERS = [
    ("C02", "Équipement de la nouvelle salle informatique",
     [("ZT-LAP-002", 0.95), ("ZT-MON-027", 0.95), ("ZT-NET-001", 0.9), ("ZT-ACC-004", 0.9)]),
]
RNG_SEED = 20260907

# --------------------------------------------------------------------------
# Second company: a hygiene and packaging distributor in Tangier (all fictional)
# --------------------------------------------------------------------------
ATLAS = {
    "COMPANY_NAME": "Atlas Hygiène & Emballage SARL", "COMPANY_ICE": "003195784000027",
    "RECEIVER": "H. Tazi",
    "BANK": "Banque du Détroit (fictive)", "BANK_RIB": "000 640 0009876543210987 31",
    "BARCODE_BASE": 5193400,
    "WAREHOUSES": [
        ("CENTRAL", "Entrepôt principal – Mghogha", "Lot 112, Zone industrielle Mghogha, Tanger", True),
        ("AGADIR", "Dépôt Agadir – Tassila", "Zone industrielle Tassila, Agadir", False),
        ("FES", "Dépôt Fès – Sidi Brahim", "Quartier industriel Sidi Brahim, Fès", False),
    ],
    "TRANSFER_DESTS": ("AGADIR", "FES"),
    "CATEGORIES": {
        "NET": ("Produits d'entretien", "Détergents, désinfectants et dégraissants."),
        "HYG": ("Hygiène et papier", "Papier toilette, essuie-mains, savons et distributeurs."),
        "EMB": ("Emballage alimentaire", "Barquettes, films, sacs et gobelets."),
        "PRO": ("Protection", "Gants, charlottes et articles jetables."),
        "MAT": ("Matériel de nettoyage", "Seaux, balais et chariots."),
    },
    "PRODUCTS": [
        ("AH-NET-001", "NET", "Détergent multi-usage 5 L", "bidon", 38, 55, 200, (5, 30), 9, "CHM"),
        ("AH-NET-002", "NET", "Eau de Javel concentrée 12° 5 L", "bidon", 22, 33, 250, (10, 40), 9, "CHM"),
        ("AH-NET-003", "NET", "Liquide vaisselle professionnel 5 L", "bidon", 41, 59, 120, (4, 20), 6, "CHM"),
        ("AH-NET-004", "NET", "Dégraissant cuisine 1 L pulvérisateur", "pièce", 18, 27, 150, (6, 24), 5, "CHM"),
        ("AH-HYG-001", "HYG", "Papier toilette industriel – colis de 12 rouleaux", "colis", 64, 89, 180, (5, 25), 9, "PAP"),
        ("AH-HYG-002", "HYG", "Essuie-mains enchevêtré – carton de 20 paquets", "carton", 145, 199, 90, (2, 12), 8, "PAP"),
        ("AH-HYG-003", "HYG", "Savon liquide mains 5 L", "bidon", 47, 69, 80, (2, 10), 5, "CHM"),
        ("AH-HYG-004", "HYG", "Distributeur d'essuie-mains mural", "unité", 160, 235, 25, (1, 4), 2, "MAT"),
        ("AH-EMB-001", "EMB", "Barquette aluminium 750 ml – carton de 500", "carton", 290, 395, 60, (1, 6), 7, "EMP"),
        ("AH-EMB-002", "EMB", "Film alimentaire 300 m", "rouleau", 52, 75, 100, (3, 15), 6, "EMP"),
        ("AH-EMB-003", "EMB", "Sac kraft à poignées – carton de 250", "carton", 210, 289, 50, (1, 5), 5, "EMP"),
        ("AH-EMB-004", "EMB", "Gobelet carton 25 cl – carton de 1000", "carton", 240, 329, 45, (1, 4), 4, "EMP"),
        ("AH-PRO-001", "PRO", "Gants nitrile – boîte de 100", "boîte", 34, 52, 300, (10, 50), 9, "MAT"),
        ("AH-PRO-002", "PRO", "Charlotte jetable – sachet de 100", "sachet", 19, 29, 120, (4, 20), 4, "MAT"),
        ("AH-MAT-001", "MAT", "Seau de lavage double 25 L avec presse", "unité", 280, 390, 15, (1, 3), 2, "MAT"),
        ("AH-MAT-002", "MAT", "Balai frange microfibre 40 cm", "unité", 65, 95, 40, (2, 8), 3, "MAT"),
    ],
    "CUSTOMERS": [
        ("C01", "Restaurant Dar Lmima", "gerance@dar-lmima.test", "+212539371122",
         "Rue de la Kasbah, Médina, Tanger", "003210450000018", 40000, 30, 1.0),
        ("C02", "Hôtel Cap Malabata", "economat@cap-malabata.test", "+212539345870",
         "Route de Malabata, Tanger", "003287610000042", 80000, 45, 1.2),
        ("C03", "Clinique Les Oliviers du Nord", "achats@oliviers-nord.test", "+212539968014",
         "Avenue Mohammed V, Tétouan", "003154920000069", 60000, 30, 0.8),
        ("C04", "Traiteur Al Baraka Événements", "contact@albaraka-traiteur.test", "+212539402267",
         "Boulevard Moulay Rachid, Tanger", "003346180000027", 50000, 30, 1.4),
        ("C05", "Groupe Scolaire Al Manar", "intendance@gs-almanar.test", "+212539913356",
         "Quartier Jnane Pacha, Larache", "003098730000051", 60000, 60, 1.3),
        ("C06", "Café-Pâtisserie La Corniche", "commandes@la-corniche.test", "+212539417730",
         "Avenue Hassan II, Asilah", "003412560000034", 25000, 30, 1.0),
        ("C07", "Résidence Hôtelière Souss Palms", "economat@souss-palms.test", "+212528826640",
         "Boulevard du 20 Août, Agadir", "003275390000086", 70000, 45, 1.1),
        ("C08", "Cantine Centrale Fès Industries", "restauration@fes-industries.test", "+212535729915",
         "Quartier industriel Bensouda, Fès", "003367240000013", 60000, 45, 0.9),
    ],
    "SUPPLIERS": [
        ("CHM", "Chimie Propre du Nord SARL", "commandes@chimie-propre.test", "+212539350410",
         "Zone industrielle Gzenaya, Tanger", "003120870000045", 3),
        ("PAP", "Papeterie Industrielle de l'Oriental", "ventes@pio-papier.test", "+212536682230",
         "Zone industrielle, Oujda", "003249610000072", 7),
        ("EMP", "EmbaPack Maroc", "orders@embapack.test", "+212522598840",
         "Zone industrielle Lissasfa, Casablanca", "003186540000029", 5),
        ("MAT", "Équipements Pro Hygiène", "contact@epro-hygiene.test", "+212537374452",
         "Zone industrielle Saknia, Kénitra", "003301970000064", 4),
    ],
    "COUNT_PICKS": ["AH-NET-001", "AH-NET-002", "AH-PRO-001", "AH-PRO-002", "AH-EMB-002"],
    "COUNT_VARIANCE": {"AH-NET-002": -3, "AH-PRO-001": -2, "AH-EMB-002": 1},
    "RETURN_PREFIX": "AH-EMB",
    "RETURN_REASON": "Deux cartons écrasés pendant le transport (contenu inutilisable).",
    "STORY_SUPPLIERS": ("PAP", "EMP"), "STORY_DAYS": 30,
    "PIPELINE": (("CHM", "SUBMITTED"), ("MAT", "DRAFT"), ("EMP", "CANCELLED")),
    "STORY_ORDERS": [
        ("C02", "Réouverture de l'hôtel après travaux",
         [("AH-HYG-001", 0.95), ("AH-HYG-002", 0.95), ("AH-HYG-003", 0.9)]),
        ("C04", "Mariage de 600 couverts – emballages à emporter",
         [("AH-EMB-001", 0.95), ("AH-EMB-004", 0.95)]),
    ],
    "RNG_SEED": 20261121,
}
PROFILES = {"zellige": {}, "atlas": ATLAS}  # zellige uses the module defaults above
CREDENTIAL_FILES = {"zellige": "test-users-credentials.txt", "atlas": "test-users-credentials-atlas.txt"}


# --------------------------------------------------------------------------
# HTTP helpers
# --------------------------------------------------------------------------
class Api:
    def __init__(self, base: str, token: str | None = None, credentials: tuple[str, str] | None = None):
        self.base = base.rstrip("/")
        self.token = token
        self.credentials = credentials

    def call(self, method: str, path: str, body=None, *, raw: bytes | None = None,
             content_type: str = "application/json", ok=(200, 201, 202)):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", content_type)
        for attempt in range(6):
            if self.token:
                req.add_header("Authorization", f"Token {self.token}")
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    payload = resp.read()
                    status = resp.status
            except urllib.error.HTTPError as exc:
                payload, status = exc.read(), exc.code
            except (ConnectionResetError, http.client.RemoteDisconnected):
                # Docker Desktop's port forwarder on Windows sometimes drops a connection before
                # it reaches the gateway (nginx logs nothing for it), so the request had no effect.
                if attempt == 5:
                    raise
                time.sleep(1 + attempt)
                continue
            # A 503 from token introspection means the request was refused before
            # any work was done, so it is safe to retry (also for POST).
            if status == 503 and b"Authentication service" in payload or status in (502, 504) and method == "GET":
                time.sleep(1 + attempt)
                continue
            # Signing in elsewhere with the same account rotates its token: sign in
            # again (the request was rejected before any work was done).
            if status in (401, 403) and b"Invalid or inactive token" in payload and self.credentials:
                self.token = login(self.base, *self.credentials).token
                continue
            break
        if status not in ok:
            raise RuntimeError(f"{method} {path} -> HTTP {status}: {payload[:600]!r}")
        return json.loads(payload) if payload else None

    def get(self, path):
        return self.call("GET", path)

    def post(self, path, body=None):
        return self.call("POST", path, body if body is not None else {})


def results(page):
    return page["results"] if isinstance(page, dict) and "results" in page else page


def read_credentials(path: Path) -> dict[str, tuple[str, str]]:
    accounts, role, email = {}, None, None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("ROLE: "):
            role = line[6:].strip()
        elif line.startswith("EMAIL: "):
            email = line[7:].strip()
        elif line.startswith("PASSWORD: ") and role and email:
            accounts[role] = (email, line[10:].strip())
    missing = {"ADMIN", "MANAGER", "EMPLOYEE"} - set(accounts)
    if missing or any(p.startswith("(") for _, p in accounts.values()):
        sys.exit(f"Credentials file is missing usable passwords for: {sorted(missing) or 'some accounts'}")
    return accounts


def login(base: str, email: str, password: str) -> Api:
    token = Api(base).post("/auth/login/", {"email": email, "password": password})["token"]
    return Api(base, token, (email, password))


def money(value) -> str:
    return str(Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def money_fr(value) -> str:
    """French/Moroccan invoice style: 12 345,60"""
    whole, cents = money(value).split(".")
    return f"{int(whole):,}".replace(",", " ") + "," + cents


# --------------------------------------------------------------------------
# Minimal PDF writer for the uploaded documents (no third-party dependency)
# --------------------------------------------------------------------------
def make_pdf(lines: list[str]) -> bytes:
    def esc(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    ops = ["BT", "/F1 11 Tf", "14 TL", "50 800 Td"]
    for i, line in enumerate(lines):
        if i == 0:
            ops += ["/F1 16 Tf", f"({esc(line)}) Tj", "/F1 11 Tf", "T*", "T*"]
        else:
            ops += [f"({esc(line)}) Tj", "T*"]
    ops.append("ET")
    stream = "\n".join(ops).encode("cp1252", errors="replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def upload_document(api: Api, filename: str, document_type: str, notes: str, lines: list[str]):
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in (("document_type", document_type), ("notes", notes)):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: application/pdf\r\n\r\n".encode() + make_pdf(lines) + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return api.call("POST", "/documents/", raw=b"".join(parts),
                    content_type=f"multipart/form-data; boundary={boundary}")


# --------------------------------------------------------------------------
# Simulation
# --------------------------------------------------------------------------
class Seeder:
    def __init__(self, base: str, credentials: dict[str, tuple[str, str]]):
        self.admin = login(base, *credentials["ADMIN"])
        self.manager = login(base, *credentials["MANAGER"])
        self.employee = login(base, *credentials["EMPLOYEE"])
        self.windows: list[tuple[float, float, str]] = []
        self.invoice_terms: dict[int, int] = {}
        self.min_stock: dict[int, str] = {}
        self.stock: dict[str, Decimal] = {}
        self.ids: dict[str, int] = {}
        self.product = {p[0]: p for p in PRODUCTS}
        self.counters = {"SO": 0, "PO": 0, "RET": 0, "TR": 0}
        self.pending_payments: list[tuple[datetime, int, Decimal, str, str]] = []
        self.open_pos: dict[str, dict] = {}
        self.stats: dict[str, int] = {}
        self.current_day = START

    # -- timing ------------------------------------------------------------
    def at(self, when: datetime, fn, *args):
        """Run one business action and remember its wall-clock window."""
        start = time.time()
        value = fn(*args)
        self.windows.append((start, time.time(), when.isoformat()))
        time.sleep(0.12)  # keeps consecutive windows clearly apart
        return value

    def bump(self, key, n=1):
        self.stats[key] = self.stats.get(key, 0) + n

    # -- master data -------------------------------------------------------
    def master_data(self):
        for code, name, address, default in WAREHOUSES:
            row = self.admin.post("/inventory/warehouses/", {
                "name": name, "address": address, "is_default": default, "is_active": True})
            self.ids[f"wh:{code}"] = row["id"]
        categories = {}
        for code, (name, description) in CATEGORIES.items():
            categories[code] = self.admin.post("/catalog/categories/", {
                "name": name, "description": description, "is_active": True})["id"]
        for i, (sku, cat, name, unit, cost, price, target, *_rest) in enumerate(PRODUCTS):
            row = self.admin.post("/catalog/products/", {
                "category": categories[cat], "name": name, "sku": sku,
                "barcode": f"611{BARCODE_BASE + i:07d}{i % 10}00"[:13], "description": name,
                "purchase_price": money(cost), "selling_price": money(price), "tax_rate": "20.00",
                "unit": unit, "is_active": True})
            self.ids[sku] = row["id"]
            self.min_stock[row["id"]] = str(max(2, round(target * 0.3)))
        for code, name, email, phone, address, ice, credit, *_ in CUSTOMERS:
            self.ids[code] = self.manager.post("/crm/customers/", {
                "name": name, "email": email, "phone": phone, "address": address,
                "ice": ice, "credit_limit": money(credit), "is_active": True})["id"]
        for code, name, email, phone, address, ice, lead in SUPPLIERS:
            self.ids[code] = self.manager.post("/crm/suppliers/", {
                "name": name, "email": email, "phone": phone, "address": address,
                "ice": ice, "lead_time_days": lead, "is_active": True})["id"]

    def opening_stock(self):
        central = self.ids["wh:CENTRAL"]
        for sku, *_rest in PRODUCTS:
            target = self.product[sku][6]
            qty = Decimal(target)
            self.employee.post("/inventory/stock-in/", {
                "warehouse_id": central, "product_id": self.ids[sku], "quantity": str(qty),
                "reference": "STOCK-INITIAL-2026", "notes": "Reprise du stock lors du passage à StockFlowAI"})
            self.stock[sku] = qty
        self.bump("opening stock lines", len(PRODUCTS))

    # -- purchasing --------------------------------------------------------
    def create_po(self, day: date, supplier: str, *, final_status="APPROVED"):
        lines = []
        for p in PRODUCTS:
            if p[9] != supplier:
                continue
            sku, target = p[0], p[6]
            on_order = sum(l["qty"] for po in self.open_pos.values() for l in po["lines"] if l["sku"] == sku)
            gap = Decimal(target) - self.stock[sku] - on_order
            if gap >= max(1, target * 0.25):
                lines.append({"sku": sku, "qty": gap})
        if not lines:
            return None
        self.counters["PO"] += 1
        number = f"BC-{day:%Y}-{self.counters['PO']:04d}"
        lead = next(s[6] for s in SUPPLIERS if s[0] == supplier)
        order = self.manager.post("/purchases/orders/", {
            "supplier_id": self.ids[supplier], "order_number": number,
            "order_date": day.isoformat(), "expected_delivery_date": (day + timedelta(days=lead)).isoformat(),
            "currency": "MAD", "discount": "0.00", "notes": "Réapprovisionnement du dépôt central",
            "items": [{"product_id": self.ids[l["sku"]], "quantity": str(l["qty"]),
                       "unit_cost": money(self.product[l["sku"]][4])} for l in lines]})
        if final_status != "DRAFT":
            self.manager.post(f"/purchases/orders/{order['id']}/submit/")
        if final_status in ("APPROVED", "CANCELLED"):
            if final_status == "APPROVED":
                self.admin.post(f"/purchases/orders/{order['id']}/approve/")
            else:
                self.manager.post(f"/purchases/orders/{order['id']}/cancel/")
        self.bump(f"purchase orders ({final_status.lower()})")
        po = {"id": order["id"], "number": number, "supplier": supplier, "lead": lead,
              "lines": [{"sku": l["sku"], "qty": l["qty"],
                         "item_id": next(i["id"] for i in order["items"] if i["product_id"] == self.ids[l["sku"]])}
                        for l in lines],
              "total": sum(l["qty"] * self.product[l["sku"]][4] for l in lines)}
        if final_status == "APPROVED":
            self.open_pos[number] = po
        return po

    def receive_po(self, number: str, when: datetime):
        po = self.open_pos.pop(number)
        receipt = self.employee.post(f"/purchases/orders/{po['id']}/receive/", {
            "warehouse_id": self.ids["wh:CENTRAL"], "idempotency_key": f"demo-receipt-{number}",
            "items": [{"purchase_order_item_id": l["item_id"], "quantity": str(l["qty"])} for l in po["lines"]]})
        for l in po["lines"]:
            self.stock[l["sku"]] += l["qty"]
        self.bump("goods receipts")
        supplier = next(s for s in SUPPLIERS if s[0] == po["supplier"])
        invoice_no = f"F{when:%y}-{RNG.randint(10000, 99999)}"
        # About one invoice in four bills a line 3 % above the order price, so the
        # three-way match on the Purchases page has real variances to show.
        increased = po["lines"][0]["sku"] if RNG.random() < 0.25 else None
        lines = [f"FACTURE N° {invoice_no}", supplier[1], supplier[4], f"ICE : {supplier[5]}", "",
                 f"Client : {COMPANY_NAME} – ICE {COMPANY_ICE}",
                 f"Date : {when:%d/%m/%Y}     Votre commande : {number}", ""]
        ht = Decimal("0")
        for l in po["lines"]:
            p = self.product[l["sku"]]
            price = (p[4] * Decimal("1.03")).quantize(Decimal("0.01")) if l["sku"] == increased else p[4]
            ht += l["qty"] * price
            lines.append(f"{l['sku']}  {p[2][:48]}  x{l['qty']}  {money_fr(price)}  =  {money_fr(l['qty'] * price)} MAD")
        tva = (ht * Decimal("0.2")).quantize(Decimal("0.01"))
        lines += ["", f"Total HT : {money_fr(ht)} MAD", f"TVA 20 % : {money_fr(tva)} MAD",
                  f"Total TTC : {money_fr(ht + tva)} MAD", "", "Règlement : virement à 60 jours."]
        document = upload_document(self.employee, f"facture-{supplier[0].lower()}-{invoice_no}.pdf",
                                   "SUPPLIER_INVOICE", f"Facture fournisseur pour {number}", lines)
        self.employee.post(f"/documents/{document['id']}/process/")  # OCR runs in documents-worker
        self.bump("documents")
        self.bump("supplier invoices sent to OCR")
        if increased:
            self.bump("supplier invoices with a price variance")
        if RNG.random() < 0.5:
            upload_document(self.employee, f"bl-{number.lower()}.pdf", "DELIVERY_NOTE",
                            f"Bon de livraison signé – {number}",
                            [f"BON DE LIVRAISON – {number}", supplier[1], f"Livré le {when:%d/%m/%Y}",
                             WAREHOUSES[0][1], ""] +
                            [f"{l['sku']}  x{l['qty']}" for l in po["lines"]] + ["", f"Reçu par : {RECEIVER}"])
            self.bump("documents")
        return receipt

    # -- sales -------------------------------------------------------------
    def sales_order(self, day_dt: datetime, *, final="INVOICED"):
        code, *_c, credit, terms, late = RNG.choice(CUSTOMERS)
        weights = [p[8] for p in PRODUCTS]
        chosen = []
        for _ in range(RNG.choices([1, 2, 3, 4], weights=[35, 35, 20, 10])[0]):
            p = RNG.choices(PRODUCTS, weights=weights)[0]
            if p[0] in [c[0] for c in chosen]:
                continue
            qty = Decimal(RNG.randint(*p[7]))
            qty = min(qty, self.stock[p[0]] - 1)  # keep at least one unit on hand
            if qty >= 1:
                chosen.append((p[0], qty))
        if not chosen:
            return None
        self.counters["SO"] += 1
        number = f"CMD-{day_dt:%Y}-{self.counters['SO']:04d}"
        subtotal = sum(q * self.product[s][5] for s, q in chosen)
        discount = Decimal(0)
        if subtotal > 30000 and RNG.random() < 0.5:
            discount = (subtotal * Decimal("0.03")).quantize(Decimal("1"))
        order = self.manager.post("/sales/orders/", {
            "customer_id": self.ids[code], "order_number": number, "discount": money(discount),
            "notes": RNG.choice(["", "", "Livraison sur site", "Retrait au dépôt", "Commande téléphonique",
                                 "Suite au devis envoyé par e-mail"]),
            "items": [{"product_id": self.ids[s], "quantity": str(q),
                       "unit_price": money(self.product[s][5])} for s, q in chosen]})
        if final == "DRAFT":
            self.bump("sales orders (draft)")
            return order
        if final == "CANCELLED":
            self.manager.post(f"/sales/orders/{order['id']}/cancel/")
            self.bump("sales orders (cancelled)")
            return order
        self.manager.post(f"/sales/orders/{order['id']}/confirm/")
        for _ in range(40):
            if self.manager.get(f"/sales/orders/{order['id']}/")["status"] == "CONFIRMED":
                break
            time.sleep(0.25)
        else:
            raise RuntimeError(f"Sales order {number} did not reach CONFIRMED")
        for s, q in chosen:
            self.stock[s] -= q
        invoice = self.manager.post(f"/sales/orders/{order['id']}/invoice/")
        self.invoice_terms[invoice["id"]] = terms
        self.bump("sales orders (invoiced)")
        if final == "VOID":
            self.admin.post(f"/sales/invoices/{invoice['id']}/void/", {
                "reason": "Facture émise sur le mauvais client ; refacturée sur le bon compte."})
            self.bump("invoices voided")
            return order
        total = Decimal(str(invoice["total"]))
        # Payment behaviour: reliable customers pay before the term, late payers after.
        delay = max(0, round(RNG.uniform(0.2, 1.1) * terms * late))
        method = "BANK_TRANSFER" if total > 8000 else RNG.choice(["BANK_TRANSFER", "CHEQUE", "CARD", "CASH"])
        if RNG.random() < 0.18 and total > 5000:
            deposit = (total * Decimal("0.4")).quantize(Decimal("0.01"))
            self.schedule_payment(day_dt + timedelta(days=RNG.randint(0, 3)), invoice["id"], deposit, "CHEQUE",
                                  f"Acompte {invoice['invoice_number']}")
            self.schedule_payment(day_dt + timedelta(days=delay + 10), invoice["id"], total - deposit, method,
                                  f"Solde {invoice['invoice_number']}")
        else:
            self.schedule_payment(day_dt + timedelta(days=delay), invoice["id"], total, method,
                                  invoice["invoice_number"])
        return order

    def schedule_payment(self, when: datetime, invoice_id: int, amount: Decimal, method: str, ref: str):
        when = when.replace(hour=RNG.randint(9, 17), minute=RNG.randint(0, 59))
        if when.date() <= self.current_day:  # today's slot already passed: next day
            when = datetime.combine(self.current_day + timedelta(days=1), when.time(), MOROCCO)
        if when.date() <= TODAY:
            self.pending_payments.append((when, invoice_id, amount, method, ref))

    def record_payment(self, when: datetime, invoice_id: int, amount: Decimal, method: str, ref: str):
        self.manager.post(f"/sales/invoices/{invoice_id}/payments/", {
            "amount": money(amount), "method": method, "reference": ref[:100],
            "idempotency_key": f"demo-pay-{invoice_id}-{money(amount)}-{when:%Y%m%d}",
            "received_at": when.isoformat()})
        self.bump("payments")

    # -- inventory operations ---------------------------------------------
    def transfer(self, day: date, destination: str):
        items = []
        for p in RNG.sample(PRODUCTS, 6):
            qty = Decimal(max(1, round(p[6] * 0.15)))
            if self.stock[p[0]] - qty > p[6] * 0.35:
                items.append({"product_id": self.ids[p[0]], "quantity": str(qty)})
                self.stock[p[0]] -= qty
        if not items:
            return
        self.counters["TR"] += 1
        ref = f"TR-{day:%Y}-{self.counters['TR']:03d}"
        self.employee.post("/inventory/transfers/", {
            "source_warehouse_id": self.ids["wh:CENTRAL"], "destination_warehouse_id": self.ids[f"wh:{destination}"],
            "idempotency_key": f"demo-{ref}", "items": items, "reference": ref,
            "notes": f"Approvisionnement de l'agence {destination.title()}"})
        self.bump("stock transfers")

    def stock_count(self, day: date):
        items = []
        for sku in COUNT_PICKS:
            counted = self.stock[sku] + COUNT_VARIANCE.get(sku, 0)
            items.append({"product_id": self.ids[sku], "counted_quantity": str(counted)})
            self.stock[sku] = counted
        self.employee.post("/inventory/stock-counts/", {
            "warehouse_id": self.ids["wh:CENTRAL"], "idempotency_key": f"demo-count-{day:%Y%m%d}",
            "items": items, "reference": f"INV-TOURNANT-{day:%Y%m%d}",
            "notes": "Inventaire tournant – articles à forte rotation"})
        self.bump("stock counts")

    def supplier_return(self, po: dict, receipt: dict):
        line = next((l for l in po["lines"] if l["sku"].startswith(RETURN_PREFIX)), po["lines"][0])
        item = next(i for i in receipt["items"] if i["product_id"] == self.ids[line["sku"]])
        item = {"id": item["goods_receipt_item_id"]}
        self.counters["RET"] += 1
        number = f"RF-{TODAY:%Y}-{self.counters['RET']:03d}"
        ret = self.manager.post(f"/purchases/orders/{po['id']}/returns/", {
            "return_number": number, "warehouse_id": self.ids["wh:CENTRAL"],
            "reason": RETURN_REASON,
            "idempotency_key": f"demo-{number}",
            "items": [{"goods_receipt_item_id": item["id"], "quantity": "2"}]})
        self.admin.post(f"/purchases/orders/{po['id']}/returns/{ret['id']}/approve/")
        self.stock[line["sku"]] -= 2
        self.bump("supplier returns")

    # -- timeline ----------------------------------------------------------
    def run(self):
        setup_time = datetime.combine(START - timedelta(days=21), datetime.min.time(), MOROCCO).replace(hour=10)
        self.at(setup_time, self.master_data)
        self.at(datetime.combine(START, datetime.min.time(), MOROCCO).replace(hour=8, minute=30), self.opening_stock)

        supplier_cycle = [s[0] for s in SUPPLIERS]
        receipts_due: list[tuple[date, str]] = []
        returned = False
        day = START + timedelta(days=1)
        po_turn = 0
        while day <= TODAY:
            self.current_day = day
            business = day.weekday() < 6  # Monday to Saturday
            # 1. deliveries arriving today
            for due, number in sorted(receipts_due):
                if due == day and number in self.open_pos:
                    po = self.open_pos[number]
                    when = datetime.combine(day, datetime.min.time(), MOROCCO).replace(hour=9, minute=RNG.randint(0, 50))
                    receipt = self.at(when, self.receive_po, number, when)
                    if not returned and day > START + timedelta(days=35) and any(
                            l["sku"].startswith(RETURN_PREFIX) for l in po["lines"]):
                        self.at(when + timedelta(days=2, hours=2), self.supplier_return, po, receipt)
                        returned = True
            # 2. payments received today
            for entry in sorted(p for p in self.pending_payments if p[0].date() == day):
                self.at(entry[0], self.record_payment, *entry)
            if business:
                # 3. purchasing twice a week, rotating suppliers
                if day.weekday() in (0, 3):
                    supplier = supplier_cycle[po_turn % len(supplier_cycle)]
                    po_turn += 1
                    # Story for the AI page (see STORY_SUPPLIERS): recent orders were skipped.
                    if supplier in STORY_SUPPLIERS and day >= TODAY - timedelta(days=STORY_DAYS):
                        supplier = None
                if day.weekday() in (0, 3) and supplier:
                    when = datetime.combine(day, datetime.min.time(), MOROCCO).replace(hour=10, minute=15)
                    po = self.at(when, self.create_po, day, supplier)
                    if po:
                        receipts_due.append((day + timedelta(days=po["lead"]), po["number"]))
                # 4. sales: activity grows slowly over the quarter
                progress = (day - START).days / 90
                n_orders = RNG.choices([0, 1, 2, 3], weights=[20 - 8 * progress, 40, 28 + 10 * progress, 12 + 8 * progress])[0]
                if day.weekday() == 5:
                    n_orders = min(n_orders, 1)
                for k in range(n_orders):
                    when = datetime.combine(day, datetime.min.time(), MOROCCO).replace(
                        hour=RNG.randint(9, 17), minute=RNG.randint(0, 59))
                    final = "INVOICED"
                    if day >= TODAY - timedelta(days=1) and k == 0:
                        final = "DRAFT"
                    elif RNG.random() < 0.03:
                        final = "CANCELLED"
                    self.at(when, lambda w=when, f=final: self.sales_order(w, final=f))
                # 5. inventory routines
                offset = (day - START).days
                if offset in (12, 40, 68):
                    self.at(datetime.combine(day, datetime.min.time(), MOROCCO).replace(hour=15), self.transfer, day, TRANSFER_DESTS[0])
                if offset in (26, 54, 82):
                    self.at(datetime.combine(day, datetime.min.time(), MOROCCO).replace(hour=15), self.transfer, day, TRANSFER_DESTS[1])
                if offset == 63:
                    self.at(datetime.combine(day, datetime.min.time(), MOROCCO).replace(hour=17), self.stock_count, day)
                if offset == 47:
                    when = datetime.combine(day, datetime.min.time(), MOROCCO).replace(hour=11, minute=20)
                    self.at(when, lambda w=when: self.sales_order(w, final="VOID"))
            # 6. monthly bank statement on the 2nd
            if day.day == 2:
                prev = (day.replace(day=1) - timedelta(days=1))
                when = datetime.combine(day, datetime.min.time(), MOROCCO).replace(hour=11)
                self.at(when, upload_document, self.manager, f"releve-bancaire-{prev:%Y-%m}.pdf", "BANK_STATEMENT",
                        f"Relevé bancaire {prev:%m/%Y}",
                        [f"RELEVÉ DE COMPTE – {prev:%m/%Y}", BANK,
                         f"Titulaire : {COMPANY_NAME}", f"RIB : {BANK_RIB}",
                         "", "Document de démonstration – montants non contractuels."])
                self.bump("documents")
            day += timedelta(days=1)

        # Pipeline at "today": one PO awaiting approval, one draft, one cancelled.
        now = datetime.now(MOROCCO).replace(second=0, microsecond=0) - timedelta(hours=1)
        for supplier, status in PIPELINE:
            self.at(now, self._pipeline_po, supplier, status)
        self.at(now, self.story_orders)
        self.at(now, upload_document, self.employee, "ticket-carburant-livraisons.pdf", "EXPENSE_RECEIPT",
                "Carburant – tournée de livraison Rabat/Kénitra",
                ["TICKET – STATION SERVICE (fictive)", f"Date : {TODAY:%d/%m/%Y}", "Gasoil : 62,40 L",
                 "Montant TTC : 850,00 MAD", "Véhicule : utilitaire de livraison"])
        self.bump("documents")

    def story_orders(self):
        """Large orders received today (STORY_ORDERS). Works on a fresh run or on an already seeded company."""
        if not STORY_ORDERS:
            return
        if "wh:CENTRAL" not in self.ids:  # --story-only: look the records up
            central = next(w for w in results(self.manager.get("/inventory/warehouses/")) if w["is_default"])
            self.ids["wh:CENTRAL"] = central["id"]
            for product in results(self.manager.get("/catalog/products/?page_size=500")):
                self.ids[product["sku"]] = product["id"]
            by_name = {c["name"]: c["id"] for c in results(self.manager.get("/crm/customers/?page_size=500"))}
            for code, name, *_ in CUSTOMERS:
                self.ids[code] = by_name[name]
        balances = {b["product_id"]: Decimal(str(b["quantity"])) for b in results(self.manager.get(
            f"/inventory/stock-balances/?warehouse_id={self.ids['wh:CENTRAL']}&page_size=500"))}
        for n, (code, note, picks) in enumerate(STORY_ORDERS, start=1):
            items = []
            for sku, share in picks:
                on_hand = balances.get(self.ids[sku], Decimal(0))
                qty = min((on_hand * Decimal(str(share))).to_integral_value(rounding="ROUND_DOWN"), on_hand - 1)
                if qty >= 1:
                    items.append({"product_id": self.ids[sku], "quantity": str(qty),
                                  "unit_price": money(self.product[sku][5])})
            if not items:
                continue
            order = self.manager.post("/sales/orders/", {
                "customer_id": self.ids[code], "order_number": f"CMD-{TODAY:%Y%m%d}-G{n}",
                "discount": "0.00", "notes": note, "items": items})
            self.manager.post(f"/sales/orders/{order['id']}/confirm/")
            for _ in range(40):
                if self.manager.get(f"/sales/orders/{order['id']}/")["status"] == "CONFIRMED":
                    break
                time.sleep(0.25)
            else:
                raise RuntimeError(f"Story order {order['order_number']} did not reach CONFIRMED")
            invoice = self.manager.post(f"/sales/orders/{order['id']}/invoice/")
            self.invoice_terms[invoice["id"]] = next(c[7] for c in CUSTOMERS if c[0] == code)
            self.bump("large orders received today")

    def _pipeline_po(self, supplier: str, status: str):
        # Force a small order even if stock is healthy.
        p = next(x for x in PRODUCTS if x[9] == supplier)
        self.counters["PO"] += 1
        number = f"BC-{TODAY:%Y}-{self.counters['PO']:04d}"
        order = self.manager.post("/purchases/orders/", {
            "supplier_id": self.ids[supplier], "order_number": number, "order_date": TODAY.isoformat(),
            "expected_delivery_date": (TODAY + timedelta(days=7)).isoformat(), "currency": "MAD",
            "discount": "0.00", "notes": "Commande en préparation",
            "items": [{"product_id": self.ids[p[0]], "quantity": str(max(2, p[6] // 3)), "unit_cost": money(p[4])}]})
        if status in ("SUBMITTED", "CANCELLED"):
            self.manager.post(f"/purchases/orders/{order['id']}/submit/")
        if status == "CANCELLED":
            self.manager.post(f"/purchases/orders/{order['id']}/cancel/")
        self.bump(f"purchase orders ({status.lower()})")


# --------------------------------------------------------------------------
# Backdating inside each service container
# --------------------------------------------------------------------------
BACKDATE_CODE = r'''
import base64, bisect, json
from datetime import datetime, timedelta, timezone
from django.apps import apps
from django.db import models, transaction

plan = json.loads(base64.b64decode(PLAN_B64))
windows = sorted((w[0], w[1], datetime.fromisoformat(w[2])) for w in plan["windows"])
starts = [w[0] for w in windows]
first, max_lag = windows[0][0], timedelta(minutes=30)
SKIP_APPS = {"contenttypes", "auth", "authtoken", "sessions", "admin"}

def remap(value):
    ts = value.timestamp()
    if ts < first - 2:
        return None
    i = max(0, bisect.bisect_right(starts, ts) - 1)
    start, end, target = windows[i]
    return target + min(timedelta(seconds=max(0.0, ts - start)), max_lag)

changed = 0
with transaction.atomic():
    for model in apps.get_models():
        if model._meta.app_label in SKIP_APPS or model._meta.proxy or not model._meta.managed:
            continue
        fields = [f.attname for f in model._meta.concrete_fields if isinstance(f, models.DateTimeField)]
        if not fields:
            continue
        for row in model._default_manager.all().values("pk", *fields).iterator():
            updates = {}
            for name in fields:
                if row[name] is not None:
                    new = remap(row[name])
                    if new is not None:
                        updates[name] = new
            if updates:
                model._default_manager.filter(pk=row["pk"]).update(**updates)
                changed += 1
    if True:
EXTRA
print(f"BACKDATED={changed}")
'''

SALES_EXTRA = r'''
    from sales.models import SalesInvoice
    from zoneinfo import ZoneInfo
    terms = {int(k): v for k, v in plan["invoice_terms"].items()}
    for inv in SalesInvoice.objects.filter(pk__in=terms).exclude(issued_at=None):  # this run's invoices only
        issue = inv.issued_at.astimezone(timezone(timedelta(hours=1))).date()
        SalesInvoice.objects.filter(pk=inv.pk).update(
            issue_date=issue, due_date=issue + timedelta(days=terms.get(inv.pk, 30)))
'''

INVENTORY_EXTRA = r'''
    from inventory.models import StockBalance
    for pid, minimum in plan["min_stock"].items():
        StockBalance.objects.filter(product_id=int(pid), warehouse__is_default=True).update(minimum_stock=minimum)
'''

AUTH_EXTRA = r'''
    from accounts.models import Company, User
    joined = datetime.fromisoformat(plan["windows"][0][2]) - timedelta(days=10)
    companies = Company.objects.filter(name=plan["company"]) if plan.get("company") else Company.objects.all()
    companies.update(created_at=joined)
    User.objects.filter(company__in=companies).update(date_joined=joined)
'''

SERVICES = {
    "auth-service": AUTH_EXTRA, "catalog-service": "", "crm-service": "", "inventory-service": INVENTORY_EXTRA,
    "sales-service": SALES_EXTRA, "purchases-service": "", "reporting-service": "",
    "documents-service": "", "audit-service": "", "ai-service": "",
}


def container_clock_offset() -> float:
    before = time.time()
    out = subprocess.run(COMPOSE + ["exec", "-T", "sales-service", "python", "-c", "import time; print(time.time())"],
                         capture_output=True, text=True, check=True).stdout
    after = time.time()
    # docker exec start-up dominates; assume the clock was read near the end.
    return float(out.strip().splitlines()[-1]) - (before + (after - before) * 0.8)


def backdate(plan: dict):
    offset = container_clock_offset()
    print(f"Container clock offset: {offset:+.2f}s")
    plan = dict(plan, windows=[(a + offset, b + offset, t) for a, b, t in plan["windows"]])
    encoded = base64.b64encode(json.dumps(plan).encode()).decode()
    for service, extra in SERVICES.items():
        extra_code = textwrap.indent(textwrap.dedent(extra).strip(), " " * 8) or " " * 8 + "pass"
        code = f"PLAN_B64 = {encoded!r}\n" + BACKDATE_CODE.replace("EXTRA", extra_code)
        result = subprocess.run(COMPOSE + ["exec", "-T", service, "python", "manage.py", "shell"],
                                input=code, capture_output=True, text=True)
        line = next((l for l in result.stdout.splitlines() if l.startswith("BACKDATED=")), None)
        if result.returncode != 0 or line is None:
            raise RuntimeError(f"Backdating failed in {service}: {result.stderr[-1500:]}")
        print(f"  {service}: {line.split('=')[1]} rows re-dated")


def wait_for_outboxes(seconds: int = 25):
    """Let outbox workers and consumers deliver the last events before re-dating."""
    print(f"Waiting {seconds}s for event delivery to reporting and audit…")
    time.sleep(seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--profile", choices=sorted(PROFILES), default="zellige",
                        help="Which fictional company to fill (created first with seed_demo_company --profile).")
    parser.add_argument("--credentials", help="Default: test-users-credentials.txt (zellige) or "
                                              "test-users-credentials-atlas.txt (atlas).")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080/api")
    parser.add_argument("--plan", help="Where the timing plan is saved (and read with --backdate-only).")
    parser.add_argument("--backdate-only", action="store_true",
                        help="Skip the simulation and only re-date rows using a saved plan.")
    parser.add_argument("--story-only", action="store_true",
                        help="On an already seeded company, only add today's large orders (STORY_ORDERS).")
    args = parser.parse_args()
    globals().update(PROFILES[args.profile])
    globals()["RNG"] = random.Random(RNG_SEED)
    suffix = "" if args.profile == "zellige" else f"-{args.profile}"
    args.credentials = args.credentials or str(ROOT / CREDENTIAL_FILES[args.profile])
    args.plan = args.plan or str(ROOT / "scripts" / "demo" / f".last-seed-plan{suffix}.json")

    if args.backdate_only:
        backdate(json.loads(Path(args.plan).read_text(encoding="utf-8")))
        print("Demo data re-dated.")
        return

    seeder = Seeder(args.base_url, read_credentials(Path(args.credentials)))
    if args.story_only:  # timestamps are "now", which is also the business date: nothing to re-date
        seeder.story_orders()
        print(f"Large orders added: {seeder.stats.get('large orders received today', 0)}")
        return
    print(f"Simulating {START} → {TODAY} through {args.base_url}")
    seeder.run()
    for key in sorted(seeder.stats):
        print(f"  {key}: {seeder.stats[key]}")
    plan = {"windows": seeder.windows, "invoice_terms": seeder.invoice_terms, "min_stock": seeder.min_stock,
            "company": COMPANY_NAME}
    Path(args.plan).write_text(json.dumps(plan), encoding="utf-8")
    wait_for_outboxes()
    backdate(plan)
    print("Demo data ready.")


if __name__ == "__main__":
    main()
