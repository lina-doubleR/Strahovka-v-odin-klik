"""Автоматические проверки демонстрационной оплаты и выпуска полиса.

Запуск: py -m unittest -v test_payment_feature
Проверяется именно демонстрационный сценарий; реальные деньги не списываются.
"""
import json
import re
import unittest
from pathlib import Path

import core

ROOT = Path(__file__).parent
APP_JS = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
SERVER = (ROOT / "server.py").read_text(encoding="utf-8")


class DemoPaymentFeatureTests(unittest.TestCase):
    def test_payment_modal_and_success_state_exist(self):
        for element_id in ("payment-modal", "payment-success", "payment-error"):
            with self.subTest(element_id=element_id):
                self.assertIn(f'id="{element_id}"', HTML)

    def test_card_form_fields_exist(self):
        for element_id in ("demo-card-number", "demo-card-name",
                           "demo-card-expiry", "demo-card-cvc"):
            with self.subTest(element_id=element_id):
                self.assertIn(f'id="{element_id}"', HTML)

    def test_card_input_validation(self):
        self.assertIn(r'/^\d{16}$/', APP_JS)
        self.assertIn(r'/^(0[1-9]|1[0-2])\/\d{2}$/', APP_JS)
        self.assertIn(r'/^\d{3}$/', APP_JS)
        self.assertIn("name.length < 3", APP_JS)

    def test_sbp_option_and_action_exist(self):
        self.assertIn('id="pay-sbp-tab"', HTML)
        self.assertIn('id="sbp-payment-panel"', HTML)
        self.assertIn('id="sbp-pay-submit"', HTML)
        self.assertIn('setPaymentMethod("card")', APP_JS)
        self.assertIn('setPaymentMethod("sbp")', APP_JS)

    def test_card_details_are_not_sent_to_server(self):
        issue_call = APP_JS[APP_JS.index('api("/api/issue"'):APP_JS.index('api("/api/issue"') + 250]
        self.assertIn('product_id: state.currentProduct.id', issue_call)
        for field in ("demo-card-number", "demo-card-name", "demo-card-expiry", "demo-card-cvc"):
            self.assertNotIn(field, issue_call)

    def test_payment_is_explicitly_demo_only(self):
        self.assertIn("completeDemoPayment", APP_JS)
        self.assertIn("Обрабатываем демо-платёж", APP_JS)
        self.assertIn("Данные карты остаются только в браузере", APP_JS)

    def test_server_has_issue_endpoint(self):
        self.assertIn('if path == "/api/issue":', SERVER)
        self.assertIn("def handle_issue(self, data: dict)", SERVER)
        self.assertIn("core.issue_policy(store, product, policy", SERVER)

    def test_issue_policy_creates_policy_record(self):
        policies = core.load_policies()
        products = core.load_products()
        product = next(p for p in products if p["id"] == "phone")
        policy = core.suggest_policy_for_product(policies, product)
        self.assertIsNotNone(policy)
        store = {"policies": [], "claims": []}
        record = core.issue_policy(store, product, policy)
        self.assertTrue(record.get("number"))
        self.assertEqual(len(store["policies"]), 1)
        self.assertEqual(store["policies"][0]["number"], record["number"])

    def test_uninsured_product_cannot_be_issued(self):
        policies = core.load_policies()
        product = {"id": "unknown", "name": "Неизвестный товар", "type": "unknown"}
        self.assertIsNone(core.suggest_policy_for_product(policies, product))


if __name__ == "__main__":
    unittest.main()
