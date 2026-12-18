"""Локальный веб-сервер для демо «Страховка в один клик».

Запуск:
    python server.py
После запуска откройте http://localhost:8000
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import core
from gigachat_client import GigaChat, GigaChatError, load_env_file
from judge_rules import demo_judge

ROOT = Path(__file__).parent
WEB_DIR = ROOT / "web"
load_env_file(ROOT / ".env")

_client = None


def get_client() -> GigaChat:
    global _client
    if _client is None:
        _client = GigaChat()
    return _client


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def read_json(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length) if length else b""
    if not raw:
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError("Некорректный JSON в запросе.") from e
    if not isinstance(data, dict):
        raise ValueError("Ожидался JSON-объект.")
    return data


def parse_iso_date(value: str, field: str) -> date:
    try:
        return core.parse_date(value)
    except Exception as e:
        raise ValueError(f"Поле «{field}»: некорректная дата.") from e


def policy_payload(policy: dict, product: dict | None = None) -> dict:
    price = core.policy_price(policy, product["price"]) if product else policy["price"]
    return {
        "id": policy["id"],
        "name": policy["name"],
        "version": policy["version"],
        "category": policy["category"],
        "product_types": policy.get("product_types", []),
        "product_type_labels": [core.PRODUCT_TYPE_RU.get(t, t) for t in policy.get("product_types", [])],
        "price": price,
        "limit": policy["limit"],
        "deductible": policy["deductible"],
        "term_months": policy["term_months"],
        "clauses": policy["clauses"],
    }


def product_payload(product: dict, policies: dict) -> dict:
    policy = core.suggest_policy_for_product(policies, product)
    return {
        "id": product["id"],
        "name": product["name"],
        "price": product["price"],
        "category": product["category"],
        "type": product.get("type"),
        "type_label": core.PRODUCT_TYPE_RU.get(product.get("type", ""), product.get("type", "Товар")),
        "policy": {
            "id": policy["id"],
            "name": policy["name"],
            "price": core.policy_price(policy, product["price"]),
        } if policy else None,
    }


def find_policy_record(store: dict, policy_number: str) -> dict | None:
    for record in store["policies"]:
        if record["number"] == policy_number:
            return record
    return None


def submission_deadline_verdict(policy: dict, event_date: date,
                                discovery_date: date | None) -> core.Verdict | None:
    """Проверка 30-дневного срока подачи (п. 3.1)."""
    today = date.today()
    reference = discovery_date or event_date
    if reference < event_date:
        return core.Verdict(
            "manual",
            "Дата обнаружения не может быть раньше даты события. Проверьте даты.",
            source="code",
        )
    if reference > today:
        return core.Verdict(
            "manual",
            "Дата обнаружения не может быть в будущем. Проверьте даты.",
            source="code",
        )
    days = (today - reference).days
    if days > 30:
        clause = next((c for c in policy["clauses"] if c["id"] == "3.1"), None)
        quote = clause["text"] if clause else None
        ref_label = "обнаружения" if discovery_date else "события"
        return core.Verdict(
            decision="manual",
            explanation=(
                f"С момента {ref_label} прошло {days} дн. Заявление нужно подать в течение 30 календарных дней. "
                f"Случай требует ручной проверки."
            ),
            clause_id="3.1" if clause else None,
            quote=quote,
            source="code",
        )
    return None


def build_situation(description: str, clarifications: list) -> str:
    situation = description.strip()
    for item in clarifications:
        if not isinstance(item, dict):
            continue
        answer = str(item.get("answer", "")).strip()
        if not answer:
            continue
        question = str(item.get("question", "")).strip()
        if question:
            situation += f"\nУточнение ({question}): {answer}"
        else:
            situation += f"\nУточнение пользователя: {answer}"
    return situation


def is_missing_key_error(exc: GigaChatError) -> bool:
    text = str(exc).lower()
    return "ключ авторизации" in text or "gigachat_auth_key" in text


def demo_explanation(policy: dict) -> str:
    """Короткое объяснение без ИИ — используется, если не настроен ключ GigaChat."""
    coverage = [c for c in policy["clauses"] if c["type"] == "coverage"]
    exclusions = [c for c in policy["clauses"] if c["type"] == "exclusion"]
    cover_text = ", ".join(c["text"].split(" (")[0].split(":")[0] for c in coverage[:2]) or "нет данных"
    exclude_text = ", ".join(c["text"].split(" (")[0].split(":")[0] for c in exclusions[:2]) or "нет данных"
    return (
        f"Покрывается: {cover_text}. "
        f"Не покрывается: {exclude_text}. "
        f"Полис действует {policy['term_months']} месяцев, лимит выплаты — "
        f"{core.fmt_money(policy['limit'])}, франшиза — {core.fmt_money(policy.get('deductible', 0))}."
    )


class Handler(BaseHTTPRequestHandler):
    server_version = "StrahovkaDemo/1.0"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[{self.log_date_time_string()}] {fmt % args}\n")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/api/products":
            policies = core.load_policies()
            products = [product_payload(p, policies) for p in core.load_products()]
            return json_response(self, 200, {"products": products})

        if path == "/api/policy":
            policy_id = (query.get("policy_id") or [""])[0]
            product_id = (query.get("product_id") or [""])[0]
            policies = core.load_policies()
            policy = policies.get(policy_id)
            if not policy:
                return json_response(self, 404, {"error": "Полис не найден."})
            product = next((p for p in core.load_products() if p["id"] == product_id), None)
            return json_response(self, 200, {
                "policy": policy_payload(policy, product),
                "product": {"id": product["id"], "name": product["name"], "price": product["price"]} if product else None,
            })

        if path == "/api/explanation":
            policy_id = (query.get("policy_id") or [""])[0]
            policy = core.load_policies().get(policy_id)
            if not policy:
                return json_response(self, 404, {"error": "Полис не найден."})
            try:
                text = core.explain_policy(get_client(), policy)
                return json_response(self, 200, {"explanation": text})
            except GigaChatError as e:
                if is_missing_key_error(e):
                    return json_response(self, 200, {
                        "explanation": demo_explanation(policy),
                        "demo": True,
                    })
                return json_response(self, 503, {"error": str(e), "explanation": None})

        if path == "/api/store":
            store = core.load_store()
            claims = []
            for c in store.get("claims", []):
                v = c.get("verdict", {})
                claims.append({
                    **c,
                    "status_title": {
                        "covered": "Выплата возможна",
                        "not_covered": "В выплате отказано",
                        "need_info": "Нужны сведения",
                        "manual": "Требуется ручная проверка",
                    }.get(v.get("decision"), "Статус неизвестен"),
                })
            return json_response(self, 200, {"policies": store.get("policies", []), "claims": claims})

        return self.serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            data = read_json(self)
        except ValueError as e:
            return json_response(self, 400, {"error": str(e)})

        if path == "/api/what-if":
            return self.handle_what_if(data)
        if path == "/api/issue":
            return self.handle_issue(data)
        if path == "/api/claims":
            return self.handle_claim(data)

        return json_response(self, 404, {"error": "Маршрут не найден."})

    def handle_what_if(self, data: dict) -> None:
        policy_id = str(data.get("policy_id", "")).strip()
        situation = str(data.get("situation", "")).strip()
        policy = core.load_policies().get(policy_id)
        if not policy:
            return json_response(self, 404, {"error": "Полис не найден."})
        if len(situation) < 10:
            return json_response(self, 400, {"error": "Опишите ситуацию подробнее (минимум 10 символов)."})
        try:
            verdict = core.judge(get_client(), policy, situation)
        except GigaChatError as e:
            if is_missing_key_error(e):
                verdict = demo_judge(policy, situation)
            else:
                return json_response(self, 503, {"error": f"ИИ сейчас недоступен: {e}"})
        return json_response(self, 200, {"verdict": verdict.to_dict()})

    def handle_issue(self, data: dict) -> None:
        product_id = str(data.get("product_id", "")).strip()
        products = core.load_products()
        product = next((p for p in products if p["id"] == product_id), None)
        if not product:
            return json_response(self, 404, {"error": "Товар не найден."})
        policies = core.load_policies()
        policy = core.suggest_policy_for_product(policies, product)
        if not policy:
            return json_response(self, 400, {"error": "Для этого товара нет доступного полиса."})
        store = core.load_store()
        record = core.issue_policy(store, product, policy, today=date.today())
        core.save_store(store)
        return json_response(self, 201, {"policy_record": record})

    def handle_claim(self, data: dict) -> None:
        policy_number = str(data.get("policy_number", "")).strip()
        description = str(data.get("description", "")).strip()
        documents_confirmed = bool(data.get("documents_confirmed"))
        clarifications = data.get("clarifications") or []
        if not isinstance(clarifications, list):
            clarifications = []

        store = core.load_store()
        record = find_policy_record(store, policy_number)
        if not record:
            return json_response(self, 404, {"error": "Полис не найден. Проверьте номер полиса."})

        if len(description) < 20:
            return json_response(self, 400, {"error": "Опишите ситуацию подробнее (не меньше 20 символов)."})
        if not documents_confirmed:
            return json_response(self, 400, {"error": "Подтвердите наличие документов для подачи заявления."})

        try:
            event_date = parse_iso_date(str(data.get("event_date", "")), "дата события")
            damage_raw = str(data.get("damage", "")).replace(" ", "").strip()
            damage = int(damage_raw)
        except (ValueError, TypeError) as e:
            msg = str(e) if str(e) else "Проверьте дату и сумму ущерба."
            return json_response(self, 400, {"error": msg})

        if damage < 0:
            return json_response(self, 400, {"error": "Сумма ущерба не может быть отрицательной."})
        if event_date > date.today():
            return json_response(self, 400, {"error": "Дата события не может быть в будущем."})

        discovery_date = None
        discovery_raw = data.get("discovery_date")
        if discovery_raw is not None and str(discovery_raw).strip():
            try:
                discovery_date = parse_iso_date(str(discovery_raw), "дата обнаружения")
            except ValueError as e:
                return json_response(self, 400, {"error": str(e)})

        policy = core.load_policies().get(record["policy_id"])
        if not policy:
            return json_response(self, 500, {"error": "Условия полиса не найдены на сервере."})

        purchase = core.parse_date(record["purchase_date"])

        # 1) Проверка срока действия полиса (код)
        verdict = core.check_period(policy, purchase, event_date)

        # 2) Проверка 30-дневного срока подачи (код)
        if verdict is None:
            verdict = submission_deadline_verdict(policy, event_date, discovery_date)

        payout = None
        if verdict is None:
            situation = build_situation(description, clarifications)
            try:
                verdict = core.judge(get_client(), policy, situation)
            except GigaChatError as e:
                if is_missing_key_error(e):
                    verdict = demo_judge(policy, situation)
                else:
                    return json_response(self, 503, {"error": f"ИИ сейчас недоступен: {e} Попробуйте ещё раз."})

            has_answers = any(str(item.get("answer", "")).strip() for item in clarifications if isinstance(item, dict))
            if verdict.decision == "need_info" and has_answers:
                verdict = core.Verdict(
                    decision="manual",
                    explanation="Недостающие сведения получены, но автоматическое решение подтвердить не удалось. Случай передан на ручную проверку.",
                    questions=verdict.questions,
                    source="code",
                )

        if verdict.decision == "covered":
            payout = core.calc_payout(policy, record["item_price"], damage)

        has_answers = any(str(item.get("answer", "")).strip() for item in clarifications if isinstance(item, dict))
        if verdict.decision == "need_info" and not has_answers:
            return json_response(self, 200, {
                "verdict": verdict.to_dict(),
                "payout": None,
                "claim": None,
                "needs_clarification": True,
            })

        claim = core.add_claim(store, record, event_date, description, damage, verdict, payout)
        core.save_store(store)
        return json_response(self, 201, {
            "verdict": verdict.to_dict(),
            "payout": payout,
            "claim": claim,
            "needs_clarification": False,
        })

    def serve_static(self, path: str) -> None:
        if path == "/":
            path = "/index.html"
        safe = (WEB_DIR / path.lstrip("/")).resolve()
        web_root = WEB_DIR.resolve()
        if not str(safe).startswith(str(web_root)) or not safe.is_file():
            index = WEB_DIR / "index.html"
            if index.is_file():
                return self.send_file(index)
            return json_response(self, 404, {"error": "Файл не найден."})
        return self.send_file(safe)

    def send_file(self, file_path: Path) -> None:
        content = file_path.read_bytes()
        ctype = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    mimetypes.add_type("application/javascript", ".js")
    try:
        server = ThreadingHTTPServer((host, port), Handler)
    except OSError as e:
        winerror = getattr(e, "winerror", None)
        if winerror in (10013, 10048) or e.errno in (48, 98):
            print(f"Не удалось занять порт {port}: он занят другой программой или зарезервирован системой.")
            print("Запустите сервер на другом порту:")
            print("  PowerShell: $env:PORT=8765; python server.py")
            print("  CMD:        set PORT=8765 && python server.py")
            return
        raise
    print(f"Сервер запущен: http://{host}:{port}")
    print("Остановка: Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    finally:
        server.server_close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    run(port=port)
