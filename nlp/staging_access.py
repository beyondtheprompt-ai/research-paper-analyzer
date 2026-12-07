"""Private hosted entry point; leave the local development entry point unchanged."""

import hmac
import os
import time
from urllib.parse import urlsplit

from flask import Response, redirect, request, session

_LOGIN = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fieldnotes private preview</title><main><h1>Fieldnotes private preview</h1>
<form method="post"><label>Reviewer access key
<input type="password" name="key" required maxlength="256" autocomplete="off">
</label><button type="submit">Open preview</button></form>{error}</main></html>"""


def _matches(candidate, secret):
    return hmac.compare_digest((candidate or "").encode("utf-8"), secret.encode("utf-8"))


def _grant(key, expiry):
    return hmac.digest(key.encode("utf-8"), str(expiry).encode("ascii"), "sha256").hex()


def install_staging_gate(target):
    @target.before_request
    def require_staging_access():
        secret = os.environ.get("RPA_STAGING_PASSWORD", "")
        session_secret = os.environ.get("RPA_SESSION_SECRET", "")
        if len(secret) < 32 or len(session_secret) < 32 or not target.config.get("SESSION_COOKIE_SECURE"):
            return Response("Private staging is not configured.", status=503)

        browser_key = os.environ.get("RPA_STAGING_BROWSER_KEY", "")
        if request.path == "/reviewer-login" and len(browser_key) >= 32:
            if request.method == "GET":
                return Response(_LOGIN.format(error=""), mimetype="text/html")
            if request.method != "POST":
                return Response(status=405)
            origin = urlsplit(request.headers.get("Origin", ""))
            if origin.scheme != "https" or origin.netloc != request.host:
                return Response("Use the sign-in page on this site.", status=403)
            if request.content_length is None or request.content_length > 4096:
                return Response(status=413)
            if not _matches(request.form.get("key"), browser_key):
                return Response(_LOGIN.format(error="<p>That access key didn’t match.</p>"),
                                status=401, mimetype="text/html")
            session.clear()
            until = int(time.time()) + 1800
            session["staging_grant"] = [until, _grant(browser_key, until)]
            return redirect("/workbench/", 303)

        if len(browser_key) >= 32:
            grant = session.get("staging_grant")
            if (isinstance(grant, list) and len(grant) == 2 and type(grant[0]) is int
                    and isinstance(grant[1], str) and grant[0] > int(time.time())
                    and _matches(grant[1], _grant(browser_key, grant[0]))):
                return None

        credentials = request.authorization
        user = credentials.username if credentials and credentials.type == "basic" else ""
        password = credentials.password if credentials and credentials.type == "basic" else ""
        if user != "reviewer" or not _matches(password, secret):
            return Response("Sign in to private staging.", status=401,
                            headers={"WWW-Authenticate": 'Basic realm="Fieldnotes staging", charset="UTF-8"'})
        return None

    @target.after_request
    def never_cache_staging(response):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response
