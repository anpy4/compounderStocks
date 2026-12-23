"""
COMPOUNDER ANALYSE - VISUALISIERUNGS-SCRIPT
============================================
Liest direkt aus JSON-Datei ohne Vorverarbeitung
Erstellt alle Visualisierungen und Reports automatisch
"""

import json
import re
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from pathlib import Path
from datetime import datetime


KENNZAHLEN = ['ROE', 'ROIC', 'FCF_Margin', 'Revenue_Growth', 'EPS_Growth', 'Debt_to_Equity', 'FCF_Yield']


def _pct(value) -> str:
    return "    n/a" if value is None or pd.isna(value) else f"{value:7.2%}"


def _num(value) -> str:
    return "   n/a" if value is None or pd.isna(value) else f"{value:6.2f}"


def find_latest_results_file() -> Path:
    """Findet die neueste Datei im Schema results_YYYYMMDD_HHMMSS.json."""
    results_dir = Path(__file__).resolve().parents[1] / "compounder_analysis"
    filename_pattern = re.compile(r"^results_(\d{8}_\d{6})\.json$")
    matching_files = []

    for path in results_dir.glob("results_*.json"):
        match = filename_pattern.fullmatch(path.name)
        if match:
            timestamp = datetime.strptime(match.group(1), "%Y%m%d_%H%M%S")
            matching_files.append((timestamp, path))

    if not matching_files:
        raise FileNotFoundError(
            f"Keine Ergebnisdatei im Format results_YYYYMMDD_HHMMSS.json "
            f"gefunden in: {results_dir}"
        )

    return max(matching_files, key=lambda item: item[0])[1]


class CompoundAnalyzer:
    """Klasse zur Analyse von Compounder-Results aus JSON"""

    def __init__(self, json_path: str):
        """
        Initialisiert den Analyzer mit JSON-Datei

        Args:
            json_path: Pfad zur results JSON-Datei
        """
        self.json_path = json_path
        self.data = self._load_json()
        self.criteria_names: List[str] = []
        self.df = self._convert_to_dataframe()
        self.n_kriterien = int(self.df['Gesamtkriterien'].max()) if len(self.df) else 0

    def _load_json(self) -> Dict:
        """Laden der JSON-Datei"""
        with open(self.json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f"✓ JSON geladen: {self.json_path}")
        print(f"✓ {len(data)} Unternehmen geladen\n")
        return data

    def _convert_to_dataframe(self) -> pd.DataFrame:
        """
        Konvertiert JSON direkt zu DataFrame.
        Ältere Ergebnisdateien (ohne Stammdaten, FCF-Rendite, Qualifikation)
        werden weiterhin unterstützt.
        """
        rows = []

        for company_name, results in self.data.items():
            try:
                kennzahlen = results['kennzahlen']
                gb = results['gesamtbewertung']
                stammdaten = results.get('stammdaten') or {}
                kriterien = results.get('erfuellt_kriterien', {})
                for kriterium in kriterien:
                    if kriterium not in self.criteria_names:
                        self.criteria_names.append(kriterium)
                legacy = 'qualifiziert' not in gb
                row = {
                    'Company': company_name,
                    'Symbol': results.get('symbol', 'N/A'),
                    'Sektor': stammdaten.get('sector'),
                    'Industrie': stammdaten.get('industry'),
                    **{k: kennzahlen.get(k, {}).get('wert') for k in KENNZAHLEN},
                    'Erfuellte_Kriterien': gb['erfuellte_kriterien'],
                    'Gesamtkriterien': gb.get('gesamtkriterien', len(kriterien)),
                    'Erfolgsquote': gb['erfolgsquote'],
                    'Durchschn_Performance': gb['durchschnittliche_performance'],
                    'Rank_Score': gb.get('rank_score') or 0.0,
                    'Quality': gb['compounder_qualitaet'],
                    'Ausschluss': results.get('ausschluss'),
                    # Alte Dateien kennen keine Mindestkriterien -> alle als Kandidaten behandeln
                    'Qualifiziert': True if legacy else bool(gb.get('qualifiziert')),
                    'Qualifikation': gb.get('qualifikation'),
                    'Rang': gb.get('rang'),
                    **{f"K_{k}": bool(v) for k, v in kriterien.items()},
                }
                rows.append(row)
            except KeyError as e:
                print(f"⚠️  Fehler bei {company_name}: {e}")
                continue

        df = pd.DataFrame(rows)
        print(f"✓ DataFrame erstellt: {len(df)} Reihen")
        return df

    @property
    def candidates(self) -> pd.DataFrame:
        """Qualifizierte, nicht ausgeschlossene Unternehmen."""
        return self.df[self.df['Qualifiziert'] & self.df['Ausschluss'].isna()]

    def print_statistics(self) -> None:
        """Druckt Gesamt-Statistiken"""
        print("\n" + "=" * 100)
        print("1. GESAMT-STATISTIKEN")
        print("=" * 100 + "\n")

        print(f"Gesamtzahl der Analysen: {len(self.df)}")
        print(f"Ausgeschlossen (Fonds, Banken, Versicherer, Rohstoffe, ...): {self.df['Ausschluss'].notna().sum()}")
        print(f"Qualifizierte Kandidaten: {len(self.candidates)}")
        print(f"\nVerteilung nach Kriterien erfüllt (von {self.n_kriterien}):")
        print(self.df['Erfuellte_Kriterien'].value_counts().sort_index(ascending=False))
        print(f"\nVerteilung nach Qualität:")
        print(self.df['Quality'].value_counts().sort_index(ascending=False))
        if self.df['Ausschluss'].notna().any():
            print(f"\nAusschlussgründe:")
            print(self.df['Ausschluss'].value_counts())

    def print_top_candidates(self, top_n: int = 10) -> None:
        """Druckt Top-N qualifizierte Kandidaten nach Rank_Score"""
        print("\n" + "=" * 100)
        print(f"2. TOP {top_n} QUALIFIZIERTE KANDIDATEN - NACH RANK_SCORE")
        print("=" * 100 + "\n")

        top = self.candidates.nlargest(top_n, 'Rank_Score')

        for idx, (i, row) in enumerate(top.iterrows(), 1):
            print(f"{idx:2d}. {row['Company'][:36]:36s} ({row['Symbol']:10s}) | "
                  f"Kriterien: {row['Erfuellte_Kriterien']}/{row['Gesamtkriterien']} | "
                  f"Score: {row['Rank_Score']:.3f} | FCF-Rendite: {_pct(row['FCF_Yield'])} | "
                  f"{row['Sektor'] or '-'} / {row['Industrie'] or '-'}")

    def print_grouped_by_criteria(self) -> None:
        """Druckt Kandidaten gruppiert nach erfüllten Kriterien"""
        print("\n" + "=" * 100)
        print("3. KANDIDATEN NACH KRITERIEN-GRUPPEN (ohne Ausgeschlossene)")
        print("=" * 100)

        eligible = self.df[self.df['Ausschluss'].isna()]
        for criteria_count in sorted(eligible['Erfuellte_Kriterien'].unique(), reverse=True):
            group = eligible[eligible['Erfuellte_Kriterien'] == criteria_count].sort_values(
                'Rank_Score', ascending=False
            )

            missing = self.n_kriterien - criteria_count
            emoji = "🟢" if missing == 0 else "🟡" if missing == 1 else "🟠" if missing <= 3 else "🔴"
            print(
                f"\n{emoji} {criteria_count}/{self.n_kriterien} Kriterien erfüllt ({len(group)} Unternehmen):")

            for idx, (i, row) in enumerate(group.iterrows(), 1):
                if idx <= 5:  # Zeige Top 5 pro Gruppe
                    print(f"   {idx}. {row['Company'][:45]:45s} | Score: {row['Rank_Score']:.3f} | "
                          f"Performance: {row['Durchschn_Performance']:.2%}")

            if len(group) > 5:
                print(f"   ... und {len(group) - 5} weitere")

    def print_detailed_top5(self) -> None:
        """Druckt detaillierte Kennzahlen für Top 5"""
        print("\n" + "=" * 100)
        print("4. DETAILLIERTE KENNZAHLEN - TOP 5 KANDIDATEN")
        print("=" * 100)

        top_5 = self.candidates.nlargest(5, 'Rank_Score')

        for idx, (i, row) in enumerate(top_5.iterrows(), 1):
            print(f"\n{idx}. {row['Company']} ({row['Symbol']}) - {row['Sektor'] or '-'} / {row['Industrie'] or '-'}")
            print(
                f"   Rank-Score: {row['Rank_Score']:.3f} | Durchschn. Performance: {row['Durchschn_Performance']:.2%}")
            print(f"   Erfüllte Kriterien: {row['Erfuellte_Kriterien']}/{row['Gesamtkriterien']} | Qualität: {row['Quality']}")
            print(f"   ├─ ROE: {_pct(row['ROE'])} | ROIC: {_pct(row['ROIC'])} | FCF-Marge: {_pct(row['FCF_Margin'])}")
            print(f"   ├─ Umsatzwachstum: {_pct(row['Revenue_Growth'])} | EPS-Wachstum: {_pct(row['EPS_Growth'])}")
            print(f"   └─ Debt/Equity: {_num(row['Debt_to_Equity'])} | FCF-Rendite: {_pct(row['FCF_Yield'])}")

    def print_problem_analysis(self) -> None:
        """Druckt Analyse der häufigsten Probleme"""
        print("\n" + "=" * 100)
        print("5. HÄUFIGSTE PROBLEME (Kriterien NICHT erfüllt, ohne Ausgeschlossene)")
        print("=" * 100 + "\n")

        eligible = self.df[self.df['Ausschluss'].isna()]
        if eligible.empty:
            print("  (Keine Unternehmen im Universum)")
            return
        problems = [
            (kriterium, int((~eligible[f"K_{kriterium}"].fillna(False).astype(bool)).sum()))
            for kriterium in self.criteria_names
        ]
        for criterion, count in sorted(problems, key=lambda x: x[1], reverse=True):
            pct = count / len(eligible) * 100
            print(f"  ❌ {criterion:30s}: {count:3d}/{len(eligible)} ({pct:5.1f}%) nicht erfüllt")

    def print_recommendations(self, top_n: int = 25) -> None:
        """Druckt Sektor-/Industrieverteilung der besten Kandidaten"""
        print("\n" + "=" * 100)
        print(f"6. KONZENTRATION DER TOP {top_n} KANDIDATEN")
        print("=" * 100 + "\n")

        top = self.candidates.nlargest(top_n, 'Rank_Score')
        if top.empty:
            print("  (Keine qualifizierten Kandidaten)")
            return
        print("Nach Sektor:")
        print(top['Sektor'].fillna('Unbekannt').value_counts().to_string())
        print("\nNach Industrie:")
        print(top['Industrie'].fillna('Unbekannt').value_counts().head(10).to_string())
        print("\n➡️  Portfolio mit Sektor-/Industrie-Obergrenzen und Puffer-Regel: python -m src.portfolio")

    def get_charts_data(self) -> Dict:
        """
        Gibt Daten für Chart-Generierung zurück
        (zur Verwendung mit create_chart tool)
        """
        top_12 = self.df.nlargest(12, 'Rank_Score')
        top_10 = self.df.nlargest(10, 'Rank_Score')

        return {
            'top_12': {
                'companies': top_12['Company'].tolist(),
                'scores': top_12['Rank_Score'].tolist(),
                'criteria': top_12['Erfuellte_Kriterien'].tolist(),
                'quality': top_12['Quality'].tolist(),
            },
            'criteria_dist': {
                'labels': [f"{c}/{self.n_kriterien} Kriterien" for c in range(self.n_kriterien, -1, -1)],
                'values': [int((self.df['Erfuellte_Kriterien'] == c).sum())
                           for c in range(self.n_kriterien, -1, -1)],
            },
            'heatmap_top10': {
                'companies': top_10['Company'].tolist(),
                'metrics': {
                    kennzahl: top_10[kennzahl].apply(
                        lambda x: "n/a" if x is None or pd.isna(x)
                        else f"{x:.2f}" if kennzahl == 'Debt_to_Equity' else f"{x:.1%}"
                    ).tolist()
                    for kennzahl in KENNZAHLEN
                },
            },
            'scatter': {
                'companies': self.df['Company'].tolist(),
                'scores': self.df['Rank_Score'].tolist(),
                'criteria': self.df['Erfuellte_Kriterien'].tolist(),
                'quality': self.df['Quality'].tolist(),
            }
        }

    def print_full_report(self) -> None:
        """Druckt vollständigen Report"""
        self.print_statistics()
        self.print_top_candidates(10)
        self.print_grouped_by_criteria()
        self.print_detailed_top5()
        self.print_problem_analysis()
        self.print_recommendations()

        print("\n" + "=" * 100)
        print("✅ REPORT VOLLSTÄNDIG")
        print("=" * 100 + "\n")

    def export_to_csv(self, output_path: str = None) -> str:
        """Exportiert DataFrame zu CSV"""
        if output_path is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = f"compounder_analysis_{timestamp}.csv"

        self.df.to_csv(output_path, index=False, encoding='utf-8')
        print(f"✓ CSV exportiert: {output_path}")
        return output_path

    def export_top_n_json(self, n: int = 15, output_path: str = None) -> str:
        """Exportiert Top-N als neue JSON"""
        if output_path is None:
            output_path = f"top_{n}_compounders.json"

        top_n = self.df.nlargest(n, 'Rank_Score')
        export_data = top_n.to_dict('records')

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)

        print(f"✓ Top-{n} JSON exportiert: {output_path}")
        return output_path


def main():
    """Hauptfunktion"""

    # Neueste Ergebnisdatei verwenden
    json_file = find_latest_results_file()

    print("=" * 100)
    print("COMPOUNDER ANALYSE - VISUALISIERUNGS-SYSTEM")
    print("=" * 100 + "\n")

    try:
        # Initialisiere Analyzer mit JSON-Datei
        analyzer = CompoundAnalyzer(json_file)

        # Drucke vollständigen Report
        analyzer.print_full_report()

        # Optional: Exportiere Ergebnisse
        # csv_path = analyzer.export_to_csv()
        # json_path = analyzer.export_top_n_json(15)

        # Erhalte Chart-Daten für weitere Verarbeitung
        chart_data = analyzer.get_charts_data()
        print(f"✓ Chart-Daten verfügbar: {len(chart_data)} Datensätze\n")

    except FileNotFoundError:
        print(f"❌ Fehler: Datei '{json_file}' nicht gefunden!")
        print("   Stelle sicher, dass die JSON-Datei im selben Verzeichnis liegt.")
    except Exception as e:
        print(f"❌ Fehler: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
