import unittest
from apex_council.graph.workflow import run_council
from apex_council.config import settings


class TestWorkflowDemo(unittest.TestCase):
    def test_demo_run(self):
        settings.demo_mode = True
        events = []

        def on_progress(msg, payload):
            events.append(msg)

        result = run_council(
            problem="CS team overloaded with tickets. Design an AI plan.",
            client_context="SaaS, 40 people",
            max_rounds=1,
            client_id="unit-test-client",
            force_demo=True,
            on_progress=on_progress,
        )
        self.assertTrue(result.get("final_synthesis"))
        self.assertIn("phase", result)
        self.assertEqual(result.get("phase"), "done")
        self.assertGreater(len(events), 2)
        self.assertIn("evaluation", result)


if __name__ == "__main__":
    unittest.main()
