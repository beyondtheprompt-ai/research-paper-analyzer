import base64
import os
import unittest
from unittest.mock import patch

from flask import Flask

class StagingGateTests(unittest.TestCase):
    def test_private_preview_cookie_needs_same_origin_and_current_key(self):
        from nlp.staging_access import install_staging_gate
        site = Flask("staging-gate-test")
        site.config.update(SECRET_KEY="session" * 12, SESSION_COOKIE_SECURE=True,
                           SESSION_COOKIE_HTTPONLY=True)
        install_staging_gate(site)
        site.add_url_rule("/workbench/", "preview", lambda: "private")
        a = site.test_client()
        url = "https://staging.example"
        env = {"RPA_STAGING_PASSWORD": "b" * 40, "RPA_SESSION_SECRET": "s" * 40,
               "RPA_STAGING_BROWSER_KEY": "q" * 40}
        with patch.dict(os.environ, env):
            self.assertEqual(a.get("/workbench/", base_url=url).status_code, 401)
            self.assertEqual(a.get("/reviewer-login", base_url=url).status_code, 200)
            self.assertEqual(a.post("/reviewer-login", base_url=url, data={"key":"q"*40},
                                    headers={"Origin":"https://other.example"}).status_code,403)
            wrong = a.post("/reviewer-login", base_url=url, data={"key":"bad"},
                           headers={"Origin":url})
            self.assertEqual(wrong.status_code,401)
            r = a.post("/reviewer-login",base_url=url,data={"key":"q"*40},
                       headers={"Origin":url})
            self.assertEqual(r.status_code,303)
            self.assertEqual(r.location,"/workbench/")
            self.assertIn("Secure",r.headers["Set-Cookie"])
            self.assertIn("HttpOnly",r.headers["Set-Cookie"])
            self.assertEqual(a.get("/workbench/",base_url=url).data,b"private")
            with patch("nlp.staging_access.time.time",return_value=10**11):
                self.assertEqual(a.get("/workbench/",base_url=url).status_code,401)
            os.environ["RPA_STAGING_BROWSER_KEY"]="n"*40
            self.assertEqual(a.get("/workbench/",base_url=url).status_code,401)
            bearer=base64.b64encode(("reviewer:"+"b"*40).encode()).decode()
            self.assertEqual(a.get("/workbench/",base_url=url,
                                   headers={"Authorization":"Basic "+bearer}).status_code,200)
