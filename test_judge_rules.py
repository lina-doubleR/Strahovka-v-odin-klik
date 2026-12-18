"""Проверки демо-судьи: причина из вопроса должна совпадать с причиной решения.

Запуск: py -m unittest -v test_judge_rules
"""
import unittest

import core
import judge_rules

POLICIES = core.load_policies()

# (полис, описание, ожидаемое решение, ожидаемый пункт)
CASES = [
    # --- Смартфон: внезапная поломка ---
    ("C", "Потух экран смартфона и он не включается", "covered", "1.1"),
    ("C", "Смартфон сам выключился и больше не реагирует на кнопки", "covered", "1.1"),
    ("C", "Экран стал черным, телефон не включается", "covered", "1.1"),
    ("C", "Смартфон перестал работать без падения и без жидкости", "covered", "1.1"),
    ("C", "Микросхема вышла из строя, смартфон не стартует", "covered", "1.1"),
    ("C", "Смартфон перегрелся и выключился", "covered", "1.1"),
    ("C", "Экран погас сам по себе, влаги не было", "covered", "1.1"),
    ("C", "Смартфон не заряжается от кабеля", "covered", "1.1"),
    # --- Смартфон: механические повреждения ---
    ("C", "Смартфон упал с кармана, на экране трещина", "covered", "1.1.1"),
    ("C", "Уронил телефон на асфальт, разбился корпус", "covered", "1.1.1"),
    ("C", "Случайное падение смартфона, трещины на корпусе", "covered", "1.1.1"),
    ("C", "Смартфон выключился после удара, экран треснул", "covered", "1.1.1"),
    ("C", "Сел на смартфон в кармане, экран треснул от давления", "covered", "1.1.2"),
    ("C", "Ударил по экрану, появилась трещина при штатной эксплуатации", "covered", "1.1.2"),
    # --- Смартфон: исключения ---
    ("C", "Пролил чай на смартфон, он выключился", "not_covered", "2.1.1"),
    ("C", "Попал под дождь, вода зашла в корпус смартфона", "not_covered", "2.1.1"),
    ("C", "Уронил смартфон в лужу, экран погас", "not_covered", "2.1.1"),
    ("C", "Пот из кармана попал в разъем смартфона", "not_covered", "2.1.1"),
    ("C", "Смартфон намок, перестал включаться", "not_covered", "2.1.1"),
    ("C", "Украли смартфон из кармана", "not_covered", "2.1.2"),
    ("C", "Потерял телефон в метро", "not_covered", "2.1.2"),
    ("C", "Оставил смартфон на столе в кафе и ушел", "not_covered", "2.1.2"),
    ("C", "Старый аккумулятор держит заряд час", "not_covered", "2.1.4"),
    ("C", "Защитное покрытие корпуса постепенно стерлось", "not_covered", "2.1.4"),
    ("C", "Специально разбил экран смартфона", "not_covered", "2.1.3"),
    ("C", "Использовал смартфон как подставку и сломал его", "not_covered", "2.1.3"),
    # --- Смартфон: unclear → уточнение, а не выдуманный отказ ---
    ("C", "Установил вирус, смартфон блокируется", "need_info", None),
    ("C", "Забыл пароль и не могу разблокировать телефон", "need_info", None),
    ("C", "Появились битые пиксели, но смартфон не падал", "need_info", None),
    ("C", "На корпусе царапина, смартфон работает", "need_info", None),
    # --- Ноутбук ---
    ("A", "Потух экран ноутбука, он больше не включается", "covered", "1.1"),
    ("A", "Ноутбук упал со стола, трещина на экране", "covered", "1.1.1"),
    ("A", "Ноутбук перестал работать без внешних повреждений", "covered", "1.1"),
    ("A", "Пролил чай на клавиатуру ноутбука", "not_covered", "2.1.1"),
    ("A", "Клавиши стерлись после долгой работы", "not_covered", "2.1.4"),
    ("A", "Украли ноутбук из офиса", "not_covered", "2.1.2"),
    # --- Наушники ---
    ("D", "Наушники упали, треснул корпус чаши", "covered", "1.1.1"),
    ("D", "Разъем зарядки наушников перестал работать", "covered", "1.1.2"),
    ("D", "Петля крепления отвалилась при обычном использовании", "covered", "1.1.2"),
    ("D", "Наушники не включаются сами по себе, без падения и влаги", "covered", "1.1"),
    ("D", "Пот попал в наушники, звук пропал", "not_covered", "2.1.1"),
    ("D", "Амбушюры износились", "not_covered", "2.1.4"),
    ("D", "Один наушник утерян", "not_covered", "2.1.2"),
    # --- Электросамокат ---
    ("E", "Электросамокат упал на бок, погнулось колесо", "covered", "1.1.1"),
    ("E", "Мотор самоката перестал работать без внешних повреждений", "covered", "1.1.2"),
    ("E", "Попал под сильный дождь, вода в электронном блоке самоката", "not_covered", "2.1.1"),
    ("E", "Покрышки износились", "not_covered", "2.1.4"),
    ("E", "Прыгал на самокате и сломал платформу", "not_covered", "2.1.3"),
    # --- Велосипед ---
    ("B", "Велосипед украли, справка из полиции есть", "covered", "1.1.1"),
    ("B", "Велосипед украли, в полицию не обращался", "not_covered", "2.1.3"),
    ("B", "Велосипед украли", "need_info", None),
    ("B", "Погнулось колесо после ДТП", "covered", "1.1.2"),
    ("B", "Вандализм: рама поцарапана, справка из полиции есть", "covered", "1.1.3"),
    ("B", "Цепь и покрышки износились", "not_covered", "2.1.2"),
    ("B", "Специально сломал раму велосипеда", "not_covered", "2.1.1"),
    ("B", "Оставил велосипед у подъезда без присмотра и ушел", "not_covered", "2.1.4"),
    ("B", "Велосипед намок под дождем", "need_info", None),
]


class JudgeRules(unittest.TestCase):
    def test_more_than_30_scenarios(self):
        self.assertGreaterEqual(len(CASES), 30)

    def test_reason_matches_question(self):
        for policy_id, description, decision, clause_id in CASES:
            with self.subTest(policy=policy_id, description=description):
                verdict = judge_rules.demo_judge(POLICIES[policy_id], description)
                self.assertEqual(verdict.decision, decision, verdict.explanation)
                self.assertEqual(verdict.clause_id, clause_id, verdict.explanation)
                self.assertIsNone(verdict.problem)
                self.assertTrue(verdict.explanation)
                if clause_id:
                    clause = next(c for c in POLICIES[policy_id]["clauses"] if c["id"] == clause_id)
                    self.assertEqual(verdict.quote, clause["text"])
                else:
                    self.assertTrue(verdict.questions)

    def test_potuh_is_not_liquid(self):
        """Регрессия: «потух» раньше совпадало с «пот» и давало отказ по жидкости."""
        tag, trigger = judge_rules.classify("потух экран и не включается")
        self.assertEqual(tag, "sudden")
        self.assertEqual(trigger, "потух")
        verdict = judge_rules.demo_judge(POLICIES["C"], "потух экран и не включается")
        self.assertEqual(verdict.decision, "covered")
        self.assertEqual(verdict.clause_id, "1.1")
        self.assertNotIn("жидкост", verdict.explanation)

    def test_words_are_matched_whole(self):
        self.assertEqual(judge_rules.classify("случайно выключился")[0], "sudden")
        self.assertEqual(judge_rules.classify("пот попал в корпус")[0], "liquid")
        self.assertEqual(judge_rules.classify("потом экран погас")[0], "sudden")
        self.assertEqual(judge_rules.classify("чашка упала со стола")[0], "impact")

    def test_negated_causes_are_not_reasons(self):
        verdict = judge_rules.demo_judge(
            POLICIES["C"], "Смартфон перестал работать без падения и без попадания жидкости"
        )
        self.assertEqual(verdict.decision, "covered")
        self.assertEqual(verdict.clause_id, "1.1")

    def test_absent_clause_is_not_invented(self):
        """У велосипеда нет исключения по жидкости — нельзя выдумывать отказ."""
        verdict = judge_rules.demo_judge(POLICIES["B"], "Велосипед намок под дождем")
        self.assertEqual(verdict.decision, "need_info")
        self.assertIsNone(verdict.clause_id)


if __name__ == "__main__":
    unittest.main()
