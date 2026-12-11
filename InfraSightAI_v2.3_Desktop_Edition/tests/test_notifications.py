import unittest
from unittest.mock import patch
from app.notifications import smtp_configured

class NotificationTests(unittest.TestCase):
    @patch.dict("os.environ", {"SMTP_HOST":"smtp.test","SMTP_FROM":"a@test.com","ALERT_EMAIL_TO":"b@test.com"}, clear=True)
    def test_smtp_configured(self): self.assertTrue(smtp_configured())
    @patch.dict("os.environ", {}, clear=True)
    def test_smtp_not_configured(self): self.assertFalse(smtp_configured())

if __name__ == "__main__": unittest.main()
