"""Run the pre-push live gate against a private analyzer with a public test PDF."""
import argparse
import http.cookiejar
import json
import os
import pathlib
import urllib.error
import urllib.parse
import urllib.request
import uuid


def client(base, password):
    handlers = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
    if password:
        credentials = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        credentials.add_password(None, base, "reviewer", password)
        handlers.append(urllib.request.HTTPBasicAuthHandler(credentials))
    return urllib.request.build_opener(*handlers)


def post(opener, base, route, payload):
    req = urllib.request.Request(base + route, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    return opener.open(req, timeout=240)


def find_expected_source(brief, expected_page, expected_excerpt):
    expected = ' '.join(expected_excerpt.casefold().split())
    if not expected:
        raise ValueError('The expected excerpt must not be empty.')
    for entry in brief.get('findings', []):
        source = entry.get('source') or {}
        excerpt = ' '.join((source.get('excerpt') or '').casefold().split())
        if source.get('page') == expected_page and expected in excerpt:
            return expected_page
    raise RuntimeError('No verified finding cites the expected passage on the expected PDF page.')


def check(base, path, expected_page=None, expected_excerpt=None):
    password = os.getenv("RPA_STAGING_PASSWORD")
    if password and urllib.parse.urlsplit(base).scheme != "https":
        raise RuntimeError("Staging credentials may only be used over HTTPS.")
    a, b = client(base, password), client(base, password)
    if password:
        try:
            with client(base, None).open(base + "/", timeout=15):
                raise RuntimeError("Private staging accepted an anonymous request.")
        except urllib.error.HTTPError as failure:
            if failure.code != 401:
                raise
    with a.open(base + "/", timeout=15) as front:
        if b'data-hosted-analysis="true"' not in front.read():
            raise RuntimeError("The app is not in hosted mode.")
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"provider_consent\"\r\n\r\n1\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"smoke.pdf\"\r\n"
            "Content-Type: application/pdf\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/api/upload", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with a.open(req, timeout=35) as uploaded:
        key = json.load(uploaded)["upload_id"]
    try:
        with post(a, base, "/api/brief", {"upload_id": key}) as stream:
            events = [json.loads(line[6:]) for line in stream if line.startswith(b"data: ")]
        result = next((event["results"] for event in events if "results" in event), None)
        if not result:
            for event in reversed(events):
                payload = event.get("data")
                if isinstance(payload, dict) and isinstance(payload.get("error"), str):
                    raise RuntimeError("Hosted analysis failed: " + payload["error"][:200])
            raise RuntimeError("Hosted analysis produced no final result.")
        brief = result.get("reading_brief", {})
        if not brief.get("findings"):
            raise RuntimeError("The hosted brief did not return a finding that passed the evidence checks.")
        pages = [entry["page"] for entry in result.get("finding_evidence", [])
                 if entry.get("status") == "located"]
        if not pages:
            raise RuntimeError("Live run did not produce a finding anchored to a PDF page.")
        page = pages[0]
        if expected_page is not None:
            page = find_expected_source(brief, expected_page, expected_excerpt)
        preview = f"/api/evidence-page/{page}"
        export = {"upload_id": key, "sections": ["summary", "key_findings"]}
        for route, payload in ((preview, {"upload_id": key}), ("/api/export", export)):
            try:
                with post(b, base, route, payload):
                    raise RuntimeError("A second session could access the first paper.")
            except urllib.error.HTTPError as failure:
                if failure.code != 404:
                    raise
        with post(a, base, preview, {"upload_id": key}) as image:
            if image.read(8) != b"\x89PNG\r\n\x1a\n":
                raise RuntimeError("The source page preview was not a PNG.")
        with post(a, base, "/api/export", export) as report:
            if report.read(5) != b"%PDF-":
                raise RuntimeError("The report was not a PDF.")
        print(f"PASS: live inference, exact page {page}, session isolation and PDF export")
    finally:
        with post(a, base, "/api/paper/delete", {"upload_id": key}) as deleted:
            if deleted.status != 204:
                raise RuntimeError("The uploaded smoke PDF could not be deleted.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("public_fixture", type=pathlib.Path)
    parser.add_argument('--expected-page', type=int, help='1-based physical PDF page')
    parser.add_argument('--expected-excerpt', help='Expected phrase from the paper, not model output')
    args = parser.parse_args()
    if (args.expected_page is None) != (args.expected_excerpt is None):
        parser.error('supply --expected-page and --expected-excerpt together')
    if args.expected_page is not None and (args.expected_page < 1 or not args.expected_excerpt.strip()):
        parser.error('provide a positive page number and nonempty excerpt')
    check(args.base_url.rstrip("/"), args.public_fixture, args.expected_page, args.expected_excerpt)
