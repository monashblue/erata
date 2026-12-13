from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.reader import (
    DEFAULT_BOUND_FORMS_PATH,
    DEFAULT_DI_KE_PATH,
    DEFAULT_KBBI_PATH,
    load_bound_forms,
    load_di_ke_rules,
    load_kbbi_nonstandard,
)

BATCH_1_KBBI: dict[str, str] = {
    # Kelompok 1: Akhiran -if salah tulis -ip
    "adaptip": "adaptif",
    "administratip": "administratif",
    "afirmatip": "afirmatif",
    "alternatip": "alternatif",
    "aplikatip": "aplikatif",
    "apresiatip": "apresiatif",
    "argumentatip": "argumentatif",
    "asertip": "asertif",
    "asosiatip": "asosiatif",
    "deduktip": "deduktif",
    "defensip": "defensif",
    "dekoratip": "dekoratif",
    "deskriptip": "deskriptif",
    "destruktip": "destruktif",
    "detektip": "detektif",
    "diskriminatip": "diskriminatif",
    "diskriptif": "deskriptif",
    "diskripsi": "deskripsi",
    "edukatip": "edukatif",
    "eksekutip": "eksekutif",
    "eksesip": "eksesif",
    "eksklusip": "eksklusif",
    "ekslusif": "eksklusif",
    "ekspansip": "ekspansif",
    "eksplosip": "eksplosif",
    "ekspresip": "ekspresif",
    "ekstensip": "ekstensif",
    "evaluatip": "evaluatif",
    "fakultatip": "fakultatif",
    "fiktip": "fiktif",
    "fluktuatip": "fluktuatif",
    "formatip": "formatif",
    "ilustratip": "ilustratif",
    "imajinatip": "imajinatif",
    "imperatip": "imperatif",
    "impulsip": "impulsif",
    "indikatip": "indikatif",
    "induktip": "induktif",
    "informatip": "informatif",
    "inisiatip": "inisiatif",
    "inklusip": "inklusif",
    "inovatip": "inovatif",
    "inspiratip": "inspiratif",
    "instinktip": "instingtif",
    "instruktip": "instruktif",
    "integratip": "integratif",
    "intensip": "intensif",
    "interaktip": "interaktif",
    "interpretatip": "interpretatif",
    "intuitip": "intuitif",
    "kognitip": "kognitif",
    "kohesip": "kohesif",
    "kolaboratip": "kolaboratif",
    "kolektip": "kolektif",
    "komparatip": "komparatif",
    "kompetitip": "kompetitif",
    "komprehensip": "komprehensif",
    "komunikatip": "komunikatif",
    "kondusip": "kondusif",
    "konfirmatip": "konfirmatif",
    "konservatip": "konservatif",
    "konstruktip": "konstruktif",
    "konsultatip": "konsultatif",
    "konsumtip": "konsumtif",
    "kontemplatip": "kontemplatif",
    "kooperatip": "kooperatif",
    "korektip": "korektif",
    "kualitatip": "kualitatif",
    "kuantitatip": "kuantitatif",
    "kumulatip": "kumulatif",
    "kuratip": "kuratif",
    "legislatip": "legislatif",
    "lukratip": "lukratif",
    "manipulatip": "manipulatif",
    "masip": "masif",
    "motip": "motif",
    "naratip": "naratif",
    "negatip": "negatif",
    "normatip": "normatif",
    "objektip": "objektif",
    "obyektip": "objektif",
    "ofensip": "ofensif",
    "operatip": "operatif",
    "paliatip": "paliatif",
    "partisipatip": "partisipatif",
    "pasip": "pasif",
    "perspektip": "perspektif",
    "persuasip": "persuasif",
    "positip": "positif",
    "prediktip": "prediktif",
    "preskriptip": "preskriptif",
    "preventip": "preventif",
    "primitip": "primitif",
    "progresip": "progresif",
    "prospektip": "prospektif",
    "protektip": "protektif",
    "provokatip": "provokatif",
    "reaktip": "reaktif",
    "reflektip": "reflektif",
    "reformatip": "reformatif",
    "regresip": "regresif",
    "relatip": "relatif",
    "representatip": "representatif",
    "represip": "represif",
    "reproduktip": "reproduktif",
    "responsip": "responsif",
    "restriktip": "restriktif",
    "retrospektip": "retrospektif",
    "selektip": "selektif",
    "sensitip": "sensitif",
    "spekulatip": "spekulatif",
    "sportip": "sportif",
    "subjektip": "subjektif",
    "substantip": "substantif",
    "subyektip": "subjektif",
    "sugestip": "sugestif",
    "sumatip": "sumatif",
    "suportip": "suportif",
    "tentatip": "tentatif",
    "transformatip": "transformatif",
    "transitip": "transitif",
    # Kelompok 2: Akhiran -al/-el (-il) dan -ivitas (-ifitas)
    "agresifitas": "agresivitas",
    "eksklusifitas": "eksklusivitas",
    "emosionil": "emosional",
    "esensiil": "esensial",
    "faktuil": "faktual",
    "finansiil": "finansial",
    "fungsionil": "fungsional",
    "idiil": "ideal",
    "intelektuil": "intelektual",
    "intensifitas": "intensivitas",
    "interaktifitas": "interaktivitas",
    "kolektifitas": "kolektivitas",
    "kompetitifitas": "kompetitivitas",
    "kondusifitas": "kondusivitas",
    "konektifitas": "konektivitas",
    "konseptuil": "konseptual",
    "konstitusionil": "konstitusional",
    "kontekstuil": "kontekstual",
    "konvensionil": "konvensional",
    "objektifitas": "objektivitas",
    "obyektifitas": "objektivitas",
    "obyektivitas": "objektivitas",
    "operasionil": "operasional",
    "organisasionil": "organisasional",
    "parsiil": "parsial",
    "pasifitas": "pasivitas",
    "personil": "personel",
    "positifitas": "positivitas",
    "potensil": "potensial",
    "profesionil": "profesional",
    "progresifitas": "progresivitas",
    "proporsionil": "proporsional",
    "relatifitas": "relativitas",
    "reproduktifitas": "reproduktivitas",
    "responsifitas": "responsivitas",
    "rituil": "ritual",
    "seksuil": "seksual",
    "sensitifitas": "sensitivitas",
    "sensuil": "sensual",
    "sportifitas": "sportivitas",
    "subjektifitas": "subjektivitas",
    "subyektifitas": "subjektivitas",
    "subyektivitas": "subjektivitas",
    "tekstuil": "tekstual",
    "virtuil": "virtual",
    "visuil": "visual",
    # Kelompok 3: Imbuhan, peluluhan K-T-S-P, dan akhiran -isasi (-isir)
    "akomodir": "akomodasi",
    "amputir": "amputasi",
    "berazaskan": "berasaskan",
    "bercengkrama": "bercengkerama",
    "berdo'a": "berdoa",
    "beresiko": "berisiko",
    "bergisi": "bergizi",
    "berhembus": "berembus",
    "berhimpit": "berimpit",
    "berhutang": "berutang",
    "berijasah": "berijazah",
    "berijin": "berizin",
    "berjadual": "berjadwal",
    "berkarir": "berkarier",
    "berkharisma": "berkarisma",
    "berkordinasi": "berkoordinasi",
    "berkwalitas": "berkualitas",
    "berobyek": "berobjek",
    "berolah raga": "berolahraga",
    "berpraktek": "berpraktik",
    "berresiko": "berisiko",
    "bersemedi": "bersemadi",
    "bersistim": "bersistem",
    "berstandard": "berstandar",
    "berstandart": "berstandar",
    "bertanggungjawab": "bertanggung jawab",
    "bertaqwa": "bertakwa",
    "bertaubat": "bertobat",
    "berterimakasih": "berterima kasih",
    "diakomodir": "diakomodasi",
    "dianalisa": "dianalisis",
    "didramatisir": "didramatisasi",
    "dieliminir": "dieliminasi",
    "diijinkan": "diizinkan",
    "dikoordinir": "dikoordinasi",
    "dilegalisir": "dilegalisasi",
    "dilokalisir": "dilokalisasi",
    "dinetralisir": "dinetralisasi",
    "dipraktekkan": "dipraktikkan",
    "direalisir": "direalisasi",
    "dirubah": "diubah",
    "disosialisir": "disosialisasi",
    "ditolerir": "ditoleransi",
    "eliminir": "eliminasi",
    "keefektipan": "keefektifan",
    "kesekertariatan": "kesekretariatan",
    "ketentraman": "ketenteraman",
    "ketidakaktipan": "ketidakaktifan",
    "ketrampilan": "keterampilan",
    "melegalisir": "melegalisasi",
    "melokalisir": "melokalisasi",
    "memfahami": "memahami",
    "memfikirkan": "memikirkan",
    "mempedulikan": "memedulikan",
    "mempelopori": "memelopori",
    "memperbaharui": "memperbarui",
    "mempercayai": "memercayai",
    "mempercayakan": "memercayakan",
    "memperdulikan": "memedulikan",
    "mempopulerkan": "memopulerkan",
    "memposisikan": "memosisikan",
    "mempublikasikan": "memublikasikan",
    "mendramatisir": "mendramatisasi",
    "menetralisir": "menetralisasi",
    "mengakomodir": "mengakomodasi",
    "mengeliminir": "mengeliminasi",
    "mengenyampingkan": "mengesampingkan",
    "menghembuskan": "mengembuskan",
    "menghimbau": "mengimbau",
    "menghimpit": "mengimpit",
    "menghisap": "mengisap",
    "mengkampanyekan": "mengampanyekan",
    "mengkarantina": "mengarantina",
    "mengkawatirkan": "mengkhawatirkan",
    "mengkomunikasikan": "mengomunikasikan",
    "mengkonfirmasi": "mengonfirmasi",
    "mengkonfirmasikan": "mengonfirmasikan",
    "mengkontrol": "mengontrol",
    "mengkonversi": "mengonversi",
    "mengkoordinasi": "mengoordinasi",
    "mengkoordinasikan": "mengoordinasikan",
    "mengkoordinir": "mengoordinasi",
    "mengkordinasi": "mengoordinasi",
    "mengkordinasikan": "mengoordinasikan",
    "mengkoreksi": "mengoreksi",
    "mengkorupsi": "mengorupsi",
    "mengkuatirkan": "mengkhawatirkan",
    "mengritik": "mengkritik",
    "mensahkan": "mengesahkan",
    "mensiasati": "menyiasati",
    "mensikapi": "menyikapi",
    "mensinyalir": "menyinyalir",
    "mensosialisasikan": "menyosialisasikan",
    "mensosialisir": "menyosialisasi",
    "mensuplai": "menyuplai",
    "mensurvei": "menyurvei",
    "mensurvey": "menyurvei",
    "mentaati": "menaati",
    "mentafsirkan": "menafsirkan",
    "mentargetkan": "menargetkan",
    "menteror": "meneror",
    "mentertawakan": "menertawakan",
    "mentiadakan": "meniadakan",
    "mentoleransi": "menoleransi",
    "mentolerir": "menoleransi",
    "menyetak": "mencetak",
    "menyicil": "mencicil",
    "menyintai": "mencintai",
    "menyiptakan": "menciptakan",
    "menyontoh": "mencontoh",
    "menyontohkan": "mencontohkan",
    "menyuci": "mencuci",
    "merealisir": "merealisasi",
    "pemfikiran": "pemikiran",
    "pemprosesan": "pemrosesan",
    "penghembusan": "pengembusan",
    "penghimbauan": "pengimbauan",
    "penghisapan": "pengisapan",
    "pengkomunikasian": "pengomunikasian",
    "pengkonsumsian": "pengonsumsian",
    "pengkoordinasian": "pengoordinasian",
    "penglepasan": "pelepasan",
    "pengrusakan": "perusakan",
    "pensosialisasian": "penyosialisasian",
    "pentafsiran": "penafsiran",
    "penterjemah": "penerjemah",
    "penterjemahan": "penerjemahan",
    "perijinan": "perizinan",
    "pernafasan": "pernapasan",
    "perobahan": "perubahan",
}


def main() -> None:
    existing = load_kbbi_nonstandard(DEFAULT_KBBI_PATH)
    bound = load_bound_forms(DEFAULT_BOUND_FORMS_PATH)
    di_ke = load_di_ke_rules(DEFAULT_DI_KE_PATH)

    blocked_keys = (
        {k.strip().lower() for k in bound["explicit_pairs"].keys()}
        | {k.strip().lower() for k in di_ke["attached_prepositions"].keys()}
        | {v.strip().lower() for v in di_ke["separated_passive_verbs"]}
    )

    merged = dict(existing)
    existing_targets = {v.strip().lower() for v in merged.values()}

    added = 0
    skipped_duplicate = 0
    skipped_conflict: list[str] = []

    for raw_bad, raw_good in BATCH_1_KBBI.items():
        bad = raw_bad.strip().lower()
        good = raw_good.strip()
        if not bad or not good or bad == good.lower():
            skipped_conflict.append(f"{bad} (tidak valid)")
            continue
        if bad in merged:
            skipped_duplicate += 1
            continue
        if bad in blocked_keys:
            skipped_conflict.append(f"{bad} (bentrok aturan EYD/di-ke)")
            continue
        if bad in existing_targets or good.lower() in merged:
            skipped_conflict.append(f"{bad} -> {good} (melingkar)")
            continue

        merged[bad] = good
        existing_targets.add(good.lower())
        added += 1

    ordered = dict(sorted(merged.items()))
    DEFAULT_KBBI_PATH.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    existing_rule_collisions = sorted(k for k in existing if k in blocked_keys)

    print(f"Entri awal        : {len(existing)}")
    print(f"Ditambahkan       : {added}")
    print(f"Dilewati duplikat : {skipped_duplicate}")
    print(f"Dilewati konflik  : {len(skipped_conflict)}")
    print(f"Total entri baru  : {len(ordered)}")
    if skipped_conflict:
        print("Detail konflik batch baru:", ", ".join(skipped_conflict))
    if existing_rule_collisions:
        print(
            f"Audit konflik data lama vs EYD/di-ke ({len(existing_rule_collisions)}): "
            + ", ".join(existing_rule_collisions)
        )


if __name__ == "__main__":
    main()