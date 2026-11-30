# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Exécute les règles de code, les tests unitaires et la couverture."""

import argparse
import io
import json
import os
import re
import sys
import tempfile
import time
import unittest
import warnings
from typing import Any, List, Optional

ROOT_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR: str = os.path.join(ROOT_DIR, "src")
for _p in (ROOT_DIR, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _extract_test_id(label: str) -> str:
    """Extrait 'pkg.mod.Class.method' depuis 'method (pkg.mod.Class)'."""
    clean: str = label.strip()
    match = re.match(r"^([^\s(]+)\s*\(([^)]+)\)", clean)
    cand: str = f"{match.group(2).strip()}.{match.group(1).strip()}" if match else clean
    return cand if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", cand) else ""


def _parse_failed(raw_cli: str) -> List[str]:
    """Parse la liste des tests KO depuis --failed-tests ou l'environnement."""
    raw: str = (raw_cli or os.environ.get("WATCH_CLIPBOARD_FAILED_TESTS", "")).strip()
    if not raw:
        return []
    if raw.startswith("["):
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [t for x in data if (t := _extract_test_id(str(x)))]
        except json.JSONDecodeError:
            pass
    return [t for p in raw.split("|") if (t := _extract_test_id(p))]


def _build_cov(data_file: str) -> Optional[Any]:
    """Construit l'instance coverage.Coverage pour src/document_extractor."""
    try:
        import coverage  # type: ignore[import-not-found]
    except ImportError:
        return None
    return coverage.Coverage(
        data_file=data_file,
        source=[os.path.join(SRC_DIR, "document_extractor")],
        omit=["*/__init__.py", "*/tests/*"],
    )
def main(argv: Optional[List[str]] = None) -> int:
    """Exécute la réparation d'URLs, les règles de code, les tests et la couverture."""
    from tools.check_code_rules import main as check_rules_main
    from tools.fix_docs_and_svg_urls import main as fix_urls_main

    warnings.simplefilter("default")
    fix_urls_main()
    if check_rules_main() != 0:
        return 1

    parser = argparse.ArgumentParser()
    parser.add_argument("--module", default="")
    parser.add_argument("--failed-tests", default="")
    parser.add_argument("--report-file", default="")
    parser.add_argument("--coverage-file", default="")
    parser.add_argument("--min-coverage", type=float, default=85.0)
    args, _ = parser.parse_known_args(argv)

    t0: float = time.perf_counter()
    failed: List[str] = _parse_failed(args.failed_tests)
    tdir: str = os.path.join(ROOT_DIR, "tests")
    mods: List[str] = sorted(
        f"tests.{f[:-3]}" for f in os.listdir(tdir) if f.startswith("test_") and f.endswith(".py")
    )
    targets: List[str] = failed or ([args.module] if args.module else mods)
    nb_targets: int = len(targets)
    print(f"=== Tests séquentiels ({nb_targets} cible(s)) ===", flush=True)

    total_run: int = 0
    all_ok: bool = True
    chunks: List[str] = []
    with tempfile.TemporaryDirectory(prefix="cov_docext_") as cov_dir:
        cov = _build_cov(os.path.join(cov_dir, ".cov"))
        if cov is not None:
            cov.start()
        for idx, tgt in enumerate(targets, start=1):
            tm: float = time.perf_counter()
            stream = io.StringIO()
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("default")
                res = unittest.TextTestRunner(stream=stream, verbosity=2).run(
                    unittest.TestLoader().loadTestsFromName(tgt)
                )
            ok: bool = res.wasSuccessful() and not caught
            all_ok = all_ok and ok
            total_run += res.testsRun
            out_s: str = stream.getvalue() + "".join(
                f"\n{w.filename}:{w.lineno}: {w.category.__name__}: {w.message}" for w in caught
            )
            chunks.append(out_s)
            pct: int = int(round((idx / max(1, nb_targets)) * 100))
            print(f"  [{idx:>2}/{nb_targets} - {pct:>3}%] [{'OK' if ok else 'FAIL'}] {tgt} ({res.testsRun} test(s), {time.perf_counter() - tm:.2f}s)", flush=True)
            if not ok:
                print(out_s, flush=True)
        if cov is not None:
            cov.stop()
            cov.save()

        cov_lines: List[str] = []
        if cov is not None:
            buf = io.StringIO()
            cov_pct: float = float(cov.report(file=buf, skip_empty=True, show_missing=True))
            cov_lines.append(f"COUVERTURE GLOBALE : {cov_pct:.1f}% ({total_run} tests unitaires)")
            for ln in buf.getvalue().splitlines():
                if "%" in ln and not ln.strip().startswith(("Name", "TOTAL", "-")):
                    cov_lines.append(" ".join(ln.split()))
            if args.coverage_file:
                os.makedirs(os.path.dirname(os.path.abspath(args.coverage_file)), exist_ok=True)
                with open(args.coverage_file, "w", encoding="utf-8") as f_c:
                    f_c.write("\n".join(cov_lines) + "\n")
            if not failed and not args.module and cov_pct < args.min_coverage:
                all_ok = False

        summary: str = f"Ran {total_run} tests in {time.perf_counter() - t0:.2f}s | {'OK' if all_ok else 'FAILED'}"
        rep: str = "\n".join(chunks + cov_lines + [summary])
        print(f"\n=== Bilan ===\n{summary}\n" + "\n".join(cov_lines), flush=True)
        if args.report_file:
            os.makedirs(os.path.dirname(os.path.abspath(args.report_file)), exist_ok=True)
            with open(args.report_file, "w", encoding="utf-8") as f_r:
                f_r.write(rep + "\n")
        return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
