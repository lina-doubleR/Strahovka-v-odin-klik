"""Пакетная проверка реального GigaChat по 40 сценариям.

Запуск: python test_real_gigachat.py
Результаты: reports/gigachat_results_*.json, .csv и .xlsx
"""
from __future__ import annotations
import csv, json, os, sys, time
from datetime import datetime
from pathlib import Path

from gigachat_client import GigaChat, GigaChatError, load_env_file
import core

ROOT = Path(__file__).parent
REPORTS = ROOT / "reports"


def main() -> int:
    load_env_file(ROOT / ".env")
    try:
        client = GigaChat()
    except GigaChatError as exc:
        print(f"ОШИБКА НАСТРОЙКИ: {exc}")
        print("Создайте .env из .env.example и задайте GIGACHAT_AUTH_KEY локально.")
        return 2

    policies = core.load_policies()
    cases = json.loads((ROOT / "test_cases_gigachat.json").read_text(encoding="utf-8"))
    pause = float(os.getenv("GIGACHAT_TEST_PAUSE", "1.0"))
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    REPORTS.mkdir(exist_ok=True)
    results = []
    print(f"Модель: {client.model} | Сценариев: {len(cases)} | Пауза: {pause:g} сек.")
    print("Ключ API не выводится и не сохраняется в отчёты.\n")

    for index, case in enumerate(cases, 1):
        policy = policies[case["policy_id"]]
        row = {**case, "policy_name": policy["name"], "raw": "", "parsed": None,
               "actual": "error", "guard_problem": "", "error": "", "match": False}
        try:
            raw = client.complete(core._fill(core._JUDGE_SYSTEM, policy),
                                  f"Ситуация:\n{case['situation']}")
            parsed = core.parse_json_object(raw)
            verdict = core.check_verdict(policy, parsed)
            row.update(raw=raw, parsed=parsed, actual=verdict.decision,
                       guard_problem=verdict.problem or "",
                       match=(verdict.decision == case["expected"]))
        except Exception as exc:  # фиксируем сбой отдельного запроса и продолжаем набор
            row["error"] = f"{type(exc).__name__}: {exc}"
        results.append(row)
        status = "OK" if row["match"] else "МИМО"
        print(f"[{index:02d}/{len(cases)}] {case['id']} ожидалось={case['expected']:<11} "
              f"получено={row['actual']:<11} {status}")
        if index < len(cases) and pause > 0:
            time.sleep(pause)

    completed = [r for r in results if not r["error"]]
    passed = sum(r["match"] for r in completed)
    summary = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "model": client.model,
        "total": len(results),
        "completed": len(completed),
        "errors": len(results) - len(completed),
        "matches": passed,
        "accuracy_all": round(passed / len(results) * 100, 1) if results else 0,
        "accuracy_completed": round(passed / len(completed) * 100, 1) if completed else 0,
        "note": "Совпадение считается после проверки ответа защитным кодом check_verdict; raw содержит исходный ответ модели."
    }
    stem = f"gigachat_results_{timestamp}"
    (REPORTS / f"{stem}.json").write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    columns = ["id", "policy_id", "policy_name", "group", "situation", "expected", "actual",
               "match", "guard_problem", "error", "raw"]
    with (REPORTS / f"{stem}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for r in results: writer.writerow({**r, "match": "ДА" if r["match"] else "НЕТ"})

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        wb = Workbook(); ws = wb.active; ws.title = "Результаты"
        ws.append(["ID", "Полис", "Группа", "Ситуация", "Ожидалось", "Ответ", "Совпало", "Проблема проверки", "Ошибка API", "Сырой ответ GigaChat"])
        for r in results:
            ws.append([r["id"], r["policy_name"], r["group"], r["situation"], r["expected"], r["actual"],
                       "ДА" if r["match"] else "НЕТ", r["guard_problem"], r["error"], r["raw"]])
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="244062")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        widths = [10, 25, 18, 60, 16, 16, 12, 45, 45, 80]
        for i, width in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
        for row in ws.iter_rows(min_row=2):
            for cell in row: cell.alignment = Alignment(wrap_text=True, vertical="top")
        sm = wb.create_sheet("Сводка")
        for key, value in summary.items(): sm.append([key, value])
        sm.column_dimensions["A"].width = 28; sm.column_dimensions["B"].width = 100
        wb.save(REPORTS / f"{stem}.xlsx")
    except ImportError:
        print("\nДля Excel установите openpyxl: python -m pip install openpyxl")

    print("\nИТОГ")
    print(f"Совпадений: {passed}/{len(results)} ({summary['accuracy_all']}%)")
    print(f"Успешных ответов API: {len(completed)}; ошибок: {summary['errors']}")
    print(f"Отчёты сохранены в папке: {REPORTS}")
    print("Важно: совпадение — это совпадение итогового решения с ожидаемым; смотрите также исходный ответ и причину защитной проверки.")
    return 0 if summary["errors"] == 0 else 1

if __name__ == "__main__":
    raise SystemExit(main())
