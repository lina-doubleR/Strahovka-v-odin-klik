"""Демонстрационный судья без ИИ: причина события → пункт условий полиса.

Главное правило: слова ищутся ЦЕЛИКОМ. Раньше «пот» совпадало с началом
слова «потух», из-за чего обычная поломка превращалась в отказ по жидкости.

Классификатор не выдумывает причины: если в описании нет явного признака,
возвращается need_info с конкретным вопросом, а не выдуманный отказ.
"""
from __future__ import annotations

import re

import core


def norm(text: str) -> str:
    text = str(text).lower().replace("ё", "е")
    return re.sub(r"\s+", " ", text).strip()


def _w(alternative: str) -> str:
    """Границы слова: «пот» не должно совпадать с «потух»."""
    return rf"(?<!\w)(?:{alternative})(?!\w)"


def _rx(*alternatives: str) -> re.Pattern:
    # Сначала длинные фразы, чтобы «удар по экрану» не сводился к «удар».
    ordered = sorted(set(alternatives), key=len, reverse=True)
    return re.compile("|".join(_w(a) for a in ordered))


# Признаки причины. Порядок групп задаёт приоритет: сначала явные причины
# (умысел, жидкость, кража), потом характер повреждения, потом «само сломалось».
PATTERNS: tuple[tuple[str, re.Pattern], ...] = (
    ("intentional", _rx(
        r"умышлен\w*", r"специально", r"намеренно", r"нарочно", r"сознательно",
        r"сам разбил", r"сам сломал", r"сам уронил", r"не по назначению",
        r"как молоток", r"как подставку", r"молотк\w*", r"подставк\w*",
        r"прыга\w*", r"прыжк\w*", r"езда по вод\w*", r"по воде",
        r"в микроволновк\w*", r"засунул в микроволновк\w*",
        r"раздавил\w*", r"проткнул\w*", r"разрезал\w*", r"подпалил\w*", r"сжег\w*",
    )),
    ("liquid", _rx(
        r"попала вода", r"попал в воду", r"попала влага",
        r"залил", r"залило", r"залила", r"затоп\w*", r"замочил\w*",
        r"пролил\w*", r"пролила", r"намок\w*", r"мокр\w*",
        r"чай|чая|чаю|чаем", r"кофе", r"вода|воды|воду|водой|воде",
        r"жидкост\w*", r"дожд\w*", r"влага|влажн\w*", r"сырость",
        r"конденсат\w*", r"пот|пота", r"вспотел\w*", r"запот\w*",
        r"запотевш\w*", r"луж\w*", r"брызг\w*", r"погрузил\w*",
        r"окунул\w*", r"в бассейн\w*", r"в ванн\w*", r"снег\w*", r"пар",
    )),
    ("theft", _rx(
        r"краж\w*", r"украд\w*", r"украл\w*", r"украли", r"похищ\w*", r"угнал\w*",
        r"утер\w*",
        # «забыл пароль» — это не утеря устройства, поэтому слово «забыл» одно не достаточно
        r"(?:потерял|потеряла|забыл|забыла) (?:телефон|смартфон|ноутбук|наушник\w*|самокат|велосипед|устройств\w*|его|ее)",
        r"оставил[^.!?]{0,60}(?:и ушел|и ушла|и ушли|без присмотра)",
        r"оставила[^.!?]{0,60}(?:и ушел|и ушла|и ушли|без присмотра)",
    )),
    ("vandalism", _rx(
        r"вандализм\w*", r"повредили третьи лица", r"хулиган\w*",
        r"поцарапал\w* кто-то", r"кто-то разбил\w*", r"напали\w*",
    )),
    ("screen_pressure", _rx(
        r"удар по экрану", r"ударил по экрану", r"давлен\w*", r"сел на",
        r"наступил\w*", r"наступила", r"сверху", r"сдавил экран",
        r"прижал экран", r"положил тяжел\w*",
    )),
    ("port", _rx(
        r"разъем\w*", r"гнезд\w*", r"порт\w*", r"кабель\w*", r"штекер\w*",
        r"перестал заряжа\w*", r"перестала заряжа\w*", r"не заряжа\w*",
        r"зарядк\w* не работа\w*", r"петл\w*", r"дужк\w*",
    )),
    ("impact", _rx(
        r"механическ\w* поврежд\w*", r"упал\w*", r"уронил\w*", r"обронил\w*",
        r"падени\w*", r"удар\w*", r"ударил\w*", r"ударился", r"трещин\w*",
        r"разбил\w*", r"разбился", r"скол\w*", r"погну\w*", r"помял\w*",
        r"сдавил\w*", r"сдавлен\w*", r"прижал\w*", r"дтп",
        r"столкновен\w*", r"наехал\w*", r"переехал\w*", r"завалило",
        r"обрушил\w*",
    )),
    ("battery_platform", _rx(
        r"материнск\w* плата\w*", r"электрон\w* блок\w*", r"платформ\w*",
        r"мотор\w*", r"контроллер\w*", r"колес\w*", r"рама\w*",
        r"дисплей\w*", r"чип\w*",
    )),
    ("wear", _rx(
        r"естественн\w*", r"износ\w*", r"старый", r"старая", r"старое",
        r"старые", r"постепенно", r"со временем", r"с годами",
        r"стер\w*", r"потер\w*", r"истощ\w*", r"выцвел\w*",
        r"покрышк\w*", r"тормозн\w*", r"тормоз\w*", r"цеп\w*",
        r"амбушюр\w*", r"аккумулятор\w* держит", r"батаре\w* держит",
        r"держал\w* меньше", r"держит\w* меньше",
    )),
    ("sudden", _rx(
        r"не включа\w*", r"потух\w*", r"погас\w*", r"выключил\w*",
        r"перегре\w*", r"нагре\w*", r"перестал работать", r"перестала работать",
        r"перестали работать", r"перестал функционировать", r"не работает",
        r"не реагиру\w*", r"умер\w*", r"черн\w* экран\w*",
        r"нет изображени\w*", r"изображени\w* пропало", r"звук пропал",
        r"пропал звук", r"перестал подавать звук", r"не воспроизводит", r"перезагружа\w*",
        r"завис\w*", r"мига\w*", r"гудит\w*", r"перегрев\w*", r"нагрева\w*",
        r"горяч\w*", r"дымит\w*", r"запах гар\w*", r"искр\w*",
        r"короткое замыкани\w*", r"вышел из строя", r"отказ\w*",
        r"не старту\w*",
    )),
    ("software", _rx(
        r"вирус\w*", r"взлом\w*", r"прошивк\w*", r"обновлен\w*",
        r"операционн\w* систем\w*", r"парол\w*", r"аккаунт\w*",
        r"блокиров\w*", r"разблокирова\w*", r"удален\w* данн\w*",
        r"фотограф\w* исчезл\w*", r"данн\w* исчезл\w*", r"приложен\w*",
        r"не установ\w*",
    )),
    ("cosmetic", _rx(
        r"царапин\w*", r"потертост\w*", r"следы использован\w*",
    )),
)

_REPORT = re.compile(
    "|".join(_w(a) for a in (r"справк\w*", r"полиц\w*", r"уголовн\w*", r"возбужд\w*"))
)
_NO_REPORT = re.compile(
    "|".join(_w(a) for a in (r"не обращал\w*", r"без справк\w*", r"справк\w* нет", r"не было справк\w*"))
)
_THEFT_WORDS = re.compile(
    "|".join(_w(a) for a in (r"краж\w*", r"украд\w*", r"украл\w*", r"похищ\w*", r"угнал\w*"))
)

_NEGATION = re.compile(r"(?:^|\s)(?:без|не|никогда|исключая)(?:\s+\w+){0,2}\s*$")


def _is_negated(text: str, start: int) -> bool:
    """«без падения», «не намокал» — это отсутствие причины, а не причина."""
    prefix = text[max(0, start - 40):start]
    prefix = re.split(r"[.!?;]", prefix)[-1]
    return _NEGATION.search(prefix) is not None


_QUESTIONS = {
    "theft_no_report": ["Есть ли справка из полиции о возбуждении уголовного дела?"],
    "theft_unknown": ["Есть ли справка из полиции о возбуждении уголовного дела?"],
    "loss": ["Где и когда вы последний раз видели устройство? Есть ли справка из полиции?"],
    "vandalism": ["Есть ли справка из полиции о повреждении третьими лицами?"],
    "wear": ["Подтвердите, что повреждение возникало постепенно, а не в результате одного события?"],
    "screen_pressure": ["Подтвердите, что повреждение возникло при обычном использовании, а не при падении?"],
    "port": ["Подтвердите, что разъём вышел из строя сам, без удара и попадания жидкости?"],
    "battery_platform": ["Подтвердите, что элемент вышел из строя внезапно, а не износился постепенно?"],
    "sudden": ["Подтвердите, что устройство перестало работать само, без падения, удара и попадания жидкости?"],
    "software": ["Подтвердите, что неисправность аппаратная, аnotin связана с обновлением, паролем или вирусом?"],
    "cosmetic": ["Есть ли нарушение работы устройства или это только внешний вид?"],
    "unknown": [
        "Опишите, что именно произошло: упало, намокло, перестало работать само "
        "или повреждение накапливалось постепенно?"
    ],
}


def classify(situation: str) -> tuple[str, str]:
    """Возвращает (причина, слова из описания, которые её подтверждают)."""
    text = norm(situation)
    for tag, pattern in PATTERNS:
        match = next((m for m in pattern.finditer(text) if not _is_negated(text, m.start())), None)
        if not match:
            continue
        trigger = match.group(0).strip()[:60]
        if tag == "theft":
            has_report = bool(_REPORT.search(text)) and not _NO_REPORT.search(text)
            if not _THEFT_WORDS.search(text):
                tag = "loss"
            elif has_report:
                tag = "theft_report"
            elif _NO_REPORT.search(text):
                tag = "theft_no_report"
            else:
                tag = "theft_unknown"
        return tag, trigger
    return "unknown", ""


def _clause(policy: dict, clause_type: str, *needles: str) -> dict | None:
    for clause in policy["clauses"]:
        if clause["type"] != clause_type:
            continue
        text = norm(clause["text"])
        if all(needle in text for needle in needles):
            return clause
    return None


def find_clause(policy: dict, purpose: str) -> dict | None:
    """Находит пункт именно в этом полисе и именно нужного смысла."""
    selectors = {
        "technical": lambda: _clause(policy, "coverage", "внезапная техническая поломка"),
        "impact": lambda: next((
            c for c in policy["clauses"]
            if c["type"] == "coverage"
            and ("механические повреждения" in norm(c["text"]) or "случайное повреждение" in norm(c["text"]))
            and "без внешних повреждений" not in norm(c["text"])
        ), None),
        "screen": lambda: _clause(policy, "coverage", "давления") or _clause(policy, "coverage", "удара"),
        "port": lambda: _clause(policy, "coverage", "разъем") or _clause(policy, "coverage", "петли"),
        "platform": lambda: _clause(policy, "coverage", "платформы"),
        "theft": lambda: _clause(policy, "coverage", "кража"),
        "vandalism": lambda: _clause(policy, "coverage", "вандализм"),
        "liquid": lambda: _clause(policy, "exclusion", "жидкост"),
        "theft_exclusion": lambda: _clause(policy, "exclusion", "кража"),
        "loss_exclusion": lambda: _clause(policy, "exclusion", "утер") or _clause(policy, "exclusion", "кража"),
        "wear": lambda: _clause(policy, "exclusion", "износ") or _clause(policy, "exclusion", "покрышек"),
        "intentional": lambda: _clause(policy, "exclusion", "умышлен") or _clause(policy, "exclusion", "не по назначению"),
    }
    selector = selectors.get(purpose)
    return selector() if selector else None


def _need_info(policy: dict, tag: str, trigger: str) -> core.Verdict:
    name = policy["name"]
    if trigger:
        explanation = f"По описанию «{trigger}» нельзя однозначно выбрать пункт условий полиса «{name}». Уточните детали."
    else:
        explanation = f"По описанию нельзя однозначно выбрать пункт условий полиса «{name}». Уточните детали."
    return core.Verdict(
        "need_info",
        explanation,
        questions=_QUESTIONS.get(tag, _QUESTIONS["unknown"]),
    )


def demo_judge(policy: dict, situation: str) -> core.Verdict:
    """Решение по правилам полиса. Причины, которых в полисе нет, → need_info."""
    tag, trigger = classify(situation)
    name = policy["name"]
    mention = f"По описанию «{trigger}». " if trigger else ""

    def verdict(purpose: str, decision: str, explanation: str) -> core.Verdict | None:
        clause = find_clause(policy, purpose)
        if not clause:
            return None
        return core.check_verdict(policy, {
            "decision": decision,
            "clause_id": clause["id"],
            "quote": clause["text"],
            "explanation": explanation,
            "questions": [],
        })

    # --- явные исключения ---
    if tag == "intentional":
        return verdict(
            "intentional", "not_covered",
            mention + f"Умышленное повреждение или использование не по назначению исключено условиями полиса «{name}».",
        ) or _need_info(policy, tag, trigger)

    if tag == "liquid":
        return verdict(
            "liquid", "not_covered",
            mention + f"Попадание жидкости прямо исключено условиями полиса «{name}».",
        ) or _need_info(policy, tag, trigger)

    if tag == "theft_no_report":
        return verdict(
            "theft_exclusion", "not_covered",
            mention + f"Кража без подтверждения из полиции не покрывается полисом «{name}».",
        ) or _need_info(policy, tag, trigger)

    if tag == "theft_unknown":
        # В A/C/D/E кража исключена всегда; в B она покрывается при справке —
        # поэтому без сведений о справке задаём вопрос, а не отказываем.
        if find_clause(policy, "theft_exclusion") and not find_clause(policy, "theft"):
            return verdict("theft_exclusion", "not_covered",
                           mention + f"Кража и утеря не покрываются полисом «{name}».")
        return _need_info(policy, tag, trigger)

    if tag == "loss":
        return verdict(
            "loss_exclusion", "not_covered",
            mention + f"Утеря устройства не покрывается полисом «{name}».",
        ) or _need_info(policy, tag, trigger)

    if tag == "wear":
        return verdict(
            "wear", "not_covered",
            mention + f"Естественный износ исключён из покрытия полиса «{name}».",
        ) or _need_info(policy, tag, trigger)

    # --- покрываемые случаи ---
    if tag == "theft_report":
        return verdict(
            "theft", "covered",
            mention + f"Кража с подтверждением из полиции входит в покрытие полиса «{name}».",
        ) or _need_info(policy, tag, trigger)

    if tag == "vandalism":
        return verdict(
            "vandalism", "covered",
            mention + f"Повреждение третьими лицами с подтверждением входит в покрытие полиса «{name}».",
        ) or _need_info(policy, tag, trigger)

    covered = {
        "screen_pressure": ("screen", "Повреждение экрана при штатной эксплуатации входит в покрытие"),
        "port": ("port", "Повреждение разъёма или крепления входит в покрытие"),
        "impact": ("impact", "Случайное падение и механические повреждения входят в покрытие"),
        "battery_platform": ("platform", "Повреждение узла при штатной эксплуатации входит в покрытие"),
        "sudden": ("technical", "Внезапная техническая поломка входит в покрытие"),
    }
    if tag in covered:
        purpose, phrase = covered[tag]
        result = verdict(purpose, "covered", mention + f"{phrase} полиса «{name}».")
        if result:
            return result
        # Например, у смартфона нет отдельного пункта про разъём — тогда это
        # внезапная поломка. У велосипеда нет ни того, ни другого → уточнение.
        fallback = verdict("technical", "covered", mention + f"Внезапная поломка входит в покрытие полиса «{name}».")
        if not fallback and tag in ("impact", "screen_pressure"):
            fallback = verdict("impact", "covered", mention + f"{phrase} полиса «{name}».")
        return fallback or _need_info(policy, tag, trigger)

    return _need_info(policy, tag, trigger)
