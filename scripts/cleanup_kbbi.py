from __future__ import annotations

import argparse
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

BATCH2_REGRESSION_KEYS = ("script",)
LEGACY_FALSE_POSITIVE_KEYS = ("sangsi", "seruling")
LEGACY_REVERSED_PAIRS: dict[str, tuple[str, str]] = {
    "mosaik": ("mozaik", "mosaik"),
    "sirop": ("sirup", "sirop"),
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Membersihkan entri regresi dan (opsional) entri lama bermasalah di KBBI."
    )
    parser.add_argument(
        "--include-legacy",
        action="store_true",
        help="Sekaligus hapus duplikat EYD/di-ke, hapus sangsi & seruling, dan balik mosaik & sirop.",
    )
    args = parser.parse_args()

    data = dict(load_kbbi_nonstandard(DEFAULT_KBBI_PATH))
    initial_count = len(data)
    removed_regression: list[str] = []
    removed_eyd_dups: list[str] = []
    removed_legacy_fp: list[str] = []
    flipped_legacy: list[str] = []

    for key in BATCH2_REGRESSION_KEYS:
        if key in data:
            del data[key]
            removed_regression.append(key)

    if args.include_legacy:
        bound = load_bound_forms(DEFAULT_BOUND_FORMS_PATH)
        di_ke = load_di_ke_rules(DEFAULT_DI_KE_PATH)
        blocked_keys = (
            {k.strip().lower() for k in bound["explicit_pairs"].keys()}
            | {k.strip().lower() for k in di_ke["attached_prepositions"].keys()}
            | {v.strip().lower() for v in di_ke["separated_passive_verbs"]}
        )

        for key in sorted(list(data.keys())):
            if key in blocked_keys:
                del data[key]
                removed_eyd_dups.append(key)

        for key in LEGACY_FALSE_POSITIVE_KEYS:
            if key in data:
                del data[key]
                removed_legacy_fp.append(key)

        for old_key, (new_key, new_val) in LEGACY_REVERSED_PAIRS.items():
            if old_key in data:
                del data[old_key]
                data[new_key] = new_val
                flipped_legacy.append(f"{old_key} -> {new_key}: {new_val}")

    ordered = dict(sorted(data.items()))
    DEFAULT_KBBI_PATH.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Entri awal             : {initial_count}")
    print(f"Dihapus (regresi)      : {len(removed_regression)} ({', '.join(removed_regression) or '-'})")
    if args.include_legacy:
        print(f"Dihapus (duplikat EYD) : {len(removed_eyd_dups)} ({', '.join(removed_eyd_dups) or '-'})")
        print(f"Dihapus (false pos)    : {len(removed_legacy_fp)} ({', '.join(removed_legacy_fp) or '-'})")
        print(f"Dibalik (KBBI V)       : {len(flipped_legacy)} ({'; '.join(flipped_legacy) or '-'})")
    print(f"Total entri akhir      : {len(ordered)}")


if __name__ == "__main__":
    main()