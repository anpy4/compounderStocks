SCHWELLENWERTE = {
    "ROE_min": 0.15,            # ↑ ERHÖHT von 0.12
    "ROE_exzellent": 0.18,
    "ROIC_min": 0.16,           # ↑ ERHÖHT von 0.12
    "ROIC_exzellent": 0.18,
    "FCF_Marge_min": 0.10,      # ↑ ERHÖHT von 0.08
    "FCF_Marge_stark": 0.12,
    "Umsatzwachstum_min": 0.08, # ↑ ERHÖHT von 0.06
    "Umsatzwachstum_stark": 0.10,
    "EPS_Wachstum_min": 0.10,   # ↑ MASSIV ERHÖHT von 0.06 !!!
    "EPS_Wachstum_stark": 0.15, # Rating band above the unchanged 10% screening minimum
    "Debt_Equity_max": 0.8,     # ↓ STARK REDUZIERT von 1.5 (WICHTIG!)
    "Debt_Equity_konservativ": 0.5, # Must be below the unchanged 0.8 screening maximum
    # Bewertung: FCF / Marktkapitalisierung. 3% entspricht P/FCF ≈ 33 ("nicht absurd teuer"),
    # 5% entspricht P/FCF = 20 ("günstig"). Die frühere 5%-Mindestgrenze hätte fast alle
    # Qualitätsunternehmen ausgeschlossen; höhere Renditen werden zusätzlich im Score belohnt.
    "FCF_Yield_min": 0.03,
    "FCF_Yield_gut": 0.05,
}

# --------------------------------------------------------------------------
# Universum: Unternehmen, für die die Kennzahlen nicht aussagekräftig sind.
# Gefiltert wird nach Yahoo-"industry" statt "sector", damit z. B. Visa oder
# Deutsche Börse (Sektor "Financial Services") im Universum bleiben.
# --------------------------------------------------------------------------
AUSSCHLUSS = {
    # Nur echte Aktien; ETFs, Fonds usw. haben keine operativen Kennzahlen.
    "erlaubte_quote_types": {"EQUITY"},
    # Investment Trusts (z. B. Polar Capital Technology) sind bei Yahoo "EQUITY",
    # haben aber keine Sektorzuordnung.
    "ohne_sektor_ausschliessen": True,
    # Komplett rohstoffgetriebene Sektoren: Kennzahlen spiegeln den Zyklus, nicht Qualität.
    "sektoren": {"Energy"},
    "industrien": {
        # Banken & Versicherer: ROIC, FCF-Marge und Debt/Equity nicht aussagekräftig
        "Banks - Diversified",
        "Banks - Regional",
        "Capital Markets",
        "Mortgage Finance",
        "Financial Conglomerates",
        "Insurance - Life",
        "Insurance - Property & Casualty",
        "Insurance - Reinsurance",
        "Insurance - Diversified",
        "Insurance - Specialty",
        "Asset Management",
        "Shell Companies",
        # Rohstoffzykliker
        "Gold",
        "Silver",
        "Other Precious Metals & Mining",
        "Copper",
        "Other Industrial Metals & Mining",
        "Steel",
        "Aluminum",
        "Coking Coal",
        "Thermal Coal",
        "Uranium",
        "Agricultural Inputs",
    },
}

# --------------------------------------------------------------------------
# Scoring: Perzentil-Rang je Kennzahl im Universum, gewichtet gemittelt (0..1).
# ROE fließt bewusst nicht ein (weitgehend redundant zu ROIC, durch Rückkäufe
# und Verschuldung verzerrbar) – bleibt aber Mindestkriterium.
# --------------------------------------------------------------------------
SCORE_GEWICHTE = {
    "ROIC": 0.25,
    "FCF_Yield": 0.25,
    "FCF_Margin": 0.15,
    "Revenue_Growth": 0.15,
    "EPS_Growth": 0.10,
    "Debt_to_Equity": 0.10,
}

# Kennzahlen, bei denen ein niedrigerer Wert besser ist.
SCORE_NIEDRIGER_BESSER = {"Debt_to_Equity"}

# Wachstum oberhalb dieser Grenze wird im Score nicht weiter belohnt
# (Erholungseffekte aus schwachen Basisjahren, z. B. +266% EPS).
SCORE_WACHSTUM_CAP = 0.50
SCORE_GEDECKELTE_KENNZAHLEN = {"Revenue_Growth", "EPS_Growth"}

# Mindestanforderungen, um überhaupt für das Portfolio in Frage zu kommen.
MINDEST_KRITERIEN = 5                 # von 7 Kriterien
PFLICHT_KRITERIEN = ("ROIC_min",)     # Kapitalrendite ist der Kern eines Compounders

# --------------------------------------------------------------------------
# Portfolio-Konstruktion (jährliches Rebalancing mit Puffer-Regel)
# --------------------------------------------------------------------------
PORTFOLIO = {
    "anzahl": 10,             # Zielanzahl Titel, gleichgewichtet
    "max_pro_sektor": 3,      # z. B. max. 3x "Technology"
    "max_pro_industrie": 2,   # z. B. max. 2x "Semiconductors"
    "halte_rang": 25,         # Bestand wird gehalten, solange Rang <= 25 und qualifiziert
}
