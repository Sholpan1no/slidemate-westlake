"""Offline accounting checks, including missing-price and scope propagation."""
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import unittest

from scripts.calculate_model_selection import calculate, value

ROOT = Path(__file__).resolve().parents[2]


class ModelSelectionCalculationTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "docs/research/model-selection-cost-inputs.json").read_text())

    def row(self, data=None, config="budget_primary", lectures=1, scenario="low"):
        return next(row for row in calculate(data or self.data)["results"]
                    if row["configuration"] == config and row["lectures"]["value"] == lectures
                    and row["scenario"] == scenario)

    def test_manual_pair_counts_and_dollar_subtotal(self):
        row = self.row()
        # One repeat * four opponents * 60 retained pairs = 240 pairs.
        # 480 calls each: Small 4 = 480*(16000*.15+4096*.6)/1e6.
        # GLM = 480*(16000*.15+4096*.5)/1e6; generation = $0.249.
        self.assertEqual(row["scenario_pairs"]["value"], "240")
        self.assertEqual(row["pairwise_calls"]["value"], "960")
        self.assertEqual(Decimal(row["stages"]["primary_pairwise"]["cost_usd"]["value"]), Decimal("2.331648"))
        self.assertEqual(Decimal(row["stages"]["second_pairwise"]["cost_usd"]["value"]), Decimal("2.13504"))
        self.assertEqual(Decimal(row["priced_core_subtotal_usd"]["value"]), Decimal("4.715688"))

    def test_five_lecture_scenario_does_not_add_implicit_language_factor(self):
        self.assertEqual(self.row(lectures=5)["pairwise_calls"]["value"], "4800")
        changed = deepcopy(self.data)
        changed["workload"]["language_variants_per_lecture"]["value"] = 2
        self.assertEqual(self.row(changed)["pairwise_calls"]["value"], "1920")

    def test_missing_price_propagates(self):
        changed = deepcopy(self.data)
        price = changed["models"][changed["configurations"]["budget_primary"]["primary_judge"]]["price_per_million_usd"]
        price["output"] = {"value": "unknown", "classification": "unknown", "evidence_ref": "test mutation"}
        row = self.row(changed)
        self.assertEqual(row["priced_core_subtotal_usd"]["value"], "unknown")
        self.assertEqual(row["complete_cost_usd"]["value"], "unknown")

    def test_unknown_components_are_not_zero_or_full_budget(self):
        row = self.row()
        self.assertEqual(row["stages"]["matching"]["calls"]["value"], "unknown")
        self.assertEqual(row["stages"]["held_out_scoring"]["cost_usd"]["value"], "unknown")
        self.assertEqual(row["complete_cost_usd"]["value"], "unknown")
        self.assertEqual(row["runtime_seconds"]["value"], "unknown")

    def test_explicit_scope_resolution_and_retry_allowance(self):
        changed = deepcopy(self.data)
        for component in changed["supplemental_components"].values():
            component["calls_per_applicable_lecture"] = {
                "value": 0, "classification": "assumption", "evidence_ref": "test: explicitly disabled"}
        for key in changed["workload"]["held_out_lecture_count"]:
            changed["workload"]["held_out_lecture_count"][key] = {
                "value": 0, "classification": "assumption", "evidence_ref": "test: disabled"}
        changed["workload"]["external_acquisition_usd_per_lecture"] = {
            "value": 0, "classification": "assumption", "evidence_ref": "test: excluded"}
        changed["workload"]["retry_allowance_fraction"] = {
            "value": "0.10", "classification": "assumption", "evidence_ref": "test scenario"}
        row = self.row(changed)
        self.assertEqual(Decimal(row["complete_cost_usd"]["value"]), Decimal("5.1872568"))

    def test_opaque_systems_prevent_full_family_certification(self):
        checks = calculate(self.data)["family_checks"]
        for check in checks.values():
            self.assertEqual(check["third_family_among_generator_and_judges"], "yes")
            self.assertEqual(check["primary_different_from_all_evaluated_systems"], "unknown")
            self.assertEqual(check["overall"], "unknown")
        changed = deepcopy(self.data)
        changed["configurations"]["budget_primary"]["primary_judge"] = changed["configurations"]["budget_primary"]["generator"]
        self.assertEqual(calculate(changed)["family_checks"]["budget_primary"]["overall"], "no")

    def test_ten_repeats_exceed_user_cap_even_with_efficient_models(self):
        changed = deepcopy(self.data)
        changed["workload"]["repeats"]["value"] = 10
        row = self.row(changed, lectures=5, scenario="expected")
        self.assertEqual(row["pairwise_calls"]["value"], "48000")
        self.assertEqual(Decimal(row["priced_core_subtotal_usd"]["value"]), Decimal("248.8344"))
        self.assertGreater(Decimal(row["priced_core_subtotal_usd"]["value"]),
                           value(changed["requested_caps"]["spending_usd"]))

    def test_reasoning_stress_can_make_backup_exceed_total_cap(self):
        changed = deepcopy(self.data)
        for key in ("primary_pairwise", "second_pairwise"):
            changed["token_budgets"][key]["output"]["value"] = 8192
        row = self.row(changed, config="budget_backup", lectures=5, scenario="high")
        self.assertEqual(Decimal(row["priced_core_subtotal_usd"]["value"]), Decimal("54.99944"))
        self.assertEqual(row["complete_cost_usd"]["value"], "unknown")

    def test_invalid_quantities_fail(self):
        for raw in [True, -1, "NaN", "Infinity"]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                value({"value": raw, "classification": "assumption"})
        with self.assertRaises(ValueError):
            value({"value": 10})

    def test_calculation_does_not_mutate_inputs(self):
        before = deepcopy(self.data)
        calculate(self.data)
        self.assertEqual(self.data, before)


if __name__ == "__main__":
    unittest.main()
