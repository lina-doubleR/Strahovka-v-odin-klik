"""Консольное демо «Страховка в один клик».

Запуск:  py main.py   (на Windows)   или   python3 main.py
"""
from pathlib import Path

import core
from gigachat_client import GigaChat, GigaChatError, load_env_file

load_env_file(Path(__file__).parent / ".env")

_client = None


def get_client():
    """Клиент GigaChat создаётся один раз, при первом обращении к ИИ."""
    global _client
    if _client is None:
        _client = GigaChat()
    return _client


def ask(prompt: str) -> str:
    return input(prompt).strip()


def choose(title: str, items: list, label):
    print(f"\n{title}")
    for i, item in enumerate(items, 1):
        print(f"  {i}. {label(item)}")
    while True:
        answer = ask("Номер (Enter — назад): ")
        if not answer:
            return None
        if answer.isdigit() and 1 <= int(answer) <= len(items):
            return items[int(answer) - 1]
        print("Такого номера нет, попробуйте ещё раз.")


def print_conditions(policy: dict) -> None:
    print(f"\nПолные условия «{policy['name']}» (версия {policy['version']}):")
    for c in policy["clauses"]:
        print(f"  {c['id']}  {c['text']}")


VERDICT_TITLES = {
    "covered": "Выплата возможна",
    "not_covered": "В выплате отказано",
    "need_info": "Нужны уточнения",
    "manual": "Передано на ручную проверку",
}
WHATIF_TITLES = {
    "covered": "Покрывается",
    "not_covered": "Не покрывается",
    "need_info": "Нужно уточнить",
    "manual": "Не удалось подтвердить ответ условиями",
}


def print_verdict(v: core.Verdict, titles: dict) -> None:
    print("\n" + "=" * 50)
    print(titles[v.decision])
    print("=" * 50)
    if v.clause_id:
        print(f"Основание: пункт {v.clause_id}")
        print(f"  «{v.quote}»")
    if v.explanation:
        print(f"Пояснение: {v.explanation}")
    for q in v.questions:
        print(f"Вопрос: {q}")


# ---------- 1. каталог, объяснение и покупка ----------

def menu_buy(store: dict) -> None:
    policies = core.load_policies()
    product = choose("Выберите товар:", core.load_products(),
                     lambda p: f"{p['name']} — {core.fmt_money(p['price'])}")
    if not product:
        return
    policy = core.suggest_policy_for_product(policies, product)
    if not policy:
        type_name = core.PRODUCT_TYPE_RU.get(product.get("type", ""), product.get("type", "—"))
        print(f"\nДля «{product['name']}» полиса нет — тип «{type_name}» не привязан ни к одному полису.")
        return
    print(f"\nЗащита для «{product['name']}»:")
    print(f"  • {policy['name']}: {core.fmt_money(core.policy_price(policy, product['price']))}, "
          f"лимит {core.fmt_money(policy['limit'])}, франшиза {core.fmt_money(policy['deductible'])}")
    policy_view = choose("Какой полис посмотреть подробнее?", [policy],
                         lambda p: f"{p['name']} — {core.fmt_money(core.policy_price(p, product['price']))}")
    if not policy_view:
        return
    try:
        print("\nКоротко: " + core.explain_policy(get_client(), policy))
    except GigaChatError as e:
        print(f"\n(Объяснение от ИИ сейчас недоступно: {e})")
    print_conditions(policy)
    price = core.policy_price(policy, product["price"])
    if ask(f"\nОформить «{policy['name']}» за {core.fmt_money(price)}? (да/нет): ").lower() in ("да", "д", "y", "yes"):
        record = core.issue_policy(store, product, policy)
        core.save_store(store)
        print(f"\nПолис {record['number']} оформлен: действует до {core.fmt_date(core.parse_date(record['end_date']))}.")

# ---------- 2. «А если?..» ----------

def menu_what_if() -> None:
    policy = choose("По какому полису проверить ситуацию?", list(core.load_policies().values()),
                    lambda p: p["name"])
    if not policy:
        return
    text = ask("Опишите ситуацию (например: «пролью чай на ноутбук»): ")
    if not text:
        return
    try:
        verdict = core.judge(get_client(), policy, text)
    except GigaChatError as e:
        print(f"\nИИ сейчас недоступен: {e}")
        return
    print_verdict(verdict, WHATIF_TITLES)
    print("\nЭто предварительный ответ до покупки, он не гарантирует выплату.")


# ---------- 3. заявление ----------

def menu_claim(store: dict) -> None:
    if not store["policies"]:
        print("\nУ вас пока нет полисов. Сначала оформите полис (пункт 1).")
        return
    record = choose("По какому полису заявление?", store["policies"],
                    lambda r: f"{r['number']} · {r['product_name']} · {r['policy_name']}"
                              f" (до {core.fmt_date(core.parse_date(r['end_date']))})")
    if not record:
        return
    policy = core.load_policies()[record["policy_id"]]

    try:
        event_date = core.parse_date(ask("Дата события (ДД.ММ.ГГГГ): "))
        damage = int(ask("Сумма ущерба по оценке ремонта, ₽: ").replace(" ", ""))
    except ValueError as e:
        print(f"\nНе получилось разобрать ввод: {e}")
        return
    description = ask("Что случилось? ")
    if len(description) < 20:
        print("\nОпишите случай подробнее (не меньше 20 символов).")
        return

    purchase = core.parse_date(record["purchase_date"])
    verdict = core.check_period(policy, purchase, event_date)
    if verdict is None:
        situation = description
        for _ in range(3):
            try:
                verdict = core.judge(get_client(), policy, situation)
            except GigaChatError as e:
                print(f"\nИИ сейчас недоступен: {e}")
                print("Заявление сохранено, решение будет вынесено позже.")
                verdict = core.Verdict("manual", "Решение ещё не вынесено: ИИ был недоступен.", source="code")
                break
            if verdict.decision != "need_info":
                break
            print_verdict(verdict, VERDICT_TITLES)
            extra = ask("\nВаш ответ (Enter — передать на ручную проверку): ")
            if not extra:
                verdict = core.Verdict("manual", "Недостающие сведения не получены, случай передан на ручную проверку.",
                                       source="code")
                break
            situation += f"\nУточнение пользователя: {extra}"
        else:
            verdict = core.Verdict("manual", "Не удалось уточнить случай, он передан на ручную проверку.", source="code")

    payout = core.calc_payout(policy, record["item_price"], damage) if verdict.decision == "covered" else None
    claim = core.add_claim(store, record, event_date, description, damage, verdict, payout)
    core.save_store(store)

    print_verdict(verdict, VERDICT_TITLES)
    if payout:
        print("\nРасчёт выплаты (считает программа, не ИИ):")
        print(f"  Ущерб: {core.fmt_money(payout['damage'])}")
        print(f"  Минус франшиза {core.fmt_money(payout['deductible'])} = {core.fmt_money(payout['after_deductible'])}")
        print(f"  Лимит выплаты: {core.fmt_money(payout['cap'])}")
        print(f"  К выплате: {core.fmt_money(payout['payout'])}")
    print(f"\nЗаявление {claim['number']} сохранено. Статус: {claim['status']}.")


# ---------- 4. мои полисы и заявления ----------

def menu_list(store: dict) -> None:
    print("\nПолисы:")
    if not store["policies"]:
        print("  пока нет")
    for r in store["policies"]:
        print(f"  {r['number']} · {r['product_name']} · {r['policy_name']} · "
              f"{core.fmt_money(r['price'])} · с {core.fmt_date(core.parse_date(r['purchase_date']))} "
              f"по {core.fmt_date(core.parse_date(r['end_date']))}")
    print("\nЗаявления:")
    if not store["claims"]:
        print("  пока нет")
    for c in store["claims"]:
        v = c["verdict"]
        payout = f", выплата {core.fmt_money(c['payout']['payout'])}" if c["payout"] else ""
        clause = f", пункт {v['clause_id']}" if v["clause_id"] else ""
        print(f"  {c['number']} · полис {c['policy_number']} · {c['status']} · "
              f"{VERDICT_TITLES[v['decision']]}{clause}{payout}")


def main() -> None:
    store = core.load_store()
    actions = {
        "1": lambda: menu_buy(store),
        "2": menu_what_if,
        "3": lambda: menu_claim(store),
        "4": lambda: menu_list(store),
    }
    while True:
        print("\n=== Страховка в один клик (демо) ===")
        print("1. Выбрать товар и оформить полис")
        print("2. «А если?..» — проверить ситуацию до покупки")
        print("3. Подать заявление о страховом случае")
        print("4. Мои полисы и заявления")
        print("0. Выход")
        choice = ask("Ваш выбор: ")
        if choice == "0":
            break
        action = actions.get(choice)
        if action:
            action()
        else:
            print("Выберите пункт из меню.")


if __name__ == "__main__":
    main()
