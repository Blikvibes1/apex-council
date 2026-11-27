import unittest
from apex_council.utils.memory import (
    load_client_memory,
    add_session_summary,
    get_relevant_memory,
    update_profile,
)


class TestMemory(unittest.TestCase):
    def test_profile_and_session(self):
        cid = "unit-mem-client"
        update_profile(cid, company="Acme", industry="SaaS")
        add_session_summary(cid, "Ticket overload", 0.8, "## Diagnosis\nWaste is high.\nRecommend phase 0.")
        mem = load_client_memory(cid)
        self.assertEqual(mem["profile"]["company"], "Acme")
        self.assertGreaterEqual(len(mem["sessions"]), 1)
        ctx = get_relevant_memory(cid)
        self.assertIn("Acme", ctx)


if __name__ == "__main__":
    unittest.main()
