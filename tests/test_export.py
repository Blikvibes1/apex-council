import unittest
from apex_council.utils.export import apply_summary_depth, generate_markdown_report, save_report, DEPTHS

SAMPLE = """
# Apex Council — Final Consensus Deliverable

## 1. Executive Diagnosis
Support is overloaded with manual triage and tribal knowledge.

## 2. Critical Gaps & Cost of Inaction
Ticket volume grows 28-35% YoY. Waste about $200k/year.

## 3. Recommended Architecture / Strategy
Build triage, copilot, and knowledge loop.

## 4. Implementation Pathway
Phase 0 diagnostic. Phase 1 build. Phase 2 retainer.

## 5. Projected ROI & Key Metrics
Payback under 5 months. 35-45% handle-time reduction.

## 6. Do's and Absolute Do-Not's
Do measure CSAT. Do not ship ungrounded chatbots.

## 7. Recommended Next Move
Authorize a diagnostic this week.
"""


class TestExport(unittest.TestCase):
    def test_depths_shrink(self):
        sizes = {d: len(apply_summary_depth(SAMPLE, d)) for d in DEPTHS}
        self.assertLess(sizes["shallow"], sizes["light"])
        self.assertLess(sizes["light"], sizes["summary"])
        self.assertLessEqual(sizes["summary"], sizes["deep"])

    def test_markdown_report_clean(self):
        md = generate_markdown_report(
            "Test problem", SAMPLE, {}, 0.8, [], depth="summary", include_process=False
        )
        self.assertIn("Test problem", md)
        self.assertNotIn("Process notes", md)

    def test_save_md_txt(self):
        md = generate_markdown_report("P", SAMPLE, {}, 0.5, [], depth="light")
        saved = save_report(md, prefix="unit_test", formats=["md", "txt"])
        self.assertIn("md", saved)
        self.assertIn("txt", saved)
        self.assertTrue(saved["md"].exists())


if __name__ == "__main__":
    unittest.main()
