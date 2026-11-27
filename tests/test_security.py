import unittest
from apex_council.utils.security import (
    hash_password, verify_password, is_safe_url, safe_calculate, csrf_token, csrf_ok,
)


class TestSecurity(unittest.TestCase):
    def test_password_hash(self):
        h = hash_password("s3cret")
        self.assertTrue(h.startswith("pbkdf2_sha256$"))
        self.assertTrue(verify_password("s3cret", h))
        self.assertFalse(verify_password("nope", h))
        self.assertTrue(verify_password("plain", "plain"))

    def test_ssrf(self):
        self.assertTrue(is_safe_url("https://example.com")[0])
        self.assertFalse(is_safe_url("http://127.0.0.1/")[0])
        self.assertFalse(is_safe_url("http://169.254.169.254/latest")[0])
        self.assertFalse(is_safe_url("file:///etc/passwd")[0])

    def test_calc(self):
        self.assertEqual(safe_calculate("10 * 3 + 1"), "31")
        self.assertIn("Only", safe_calculate("os.system('x')"))

    def test_csrf(self):
        t = csrf_token("secret", "abc")
        self.assertTrue(csrf_ok("secret", "abc", t))
        self.assertFalse(csrf_ok("secret", "abc", "bad"))


if __name__ == "__main__":
    unittest.main()
