"""Admin UI with the real FastAPI stack on the isolated PostgreSQL test transaction."""

from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect


def test_administration_page_renders_authorized_directory(stage2_client, page):
    # Relay browser API calls to the isolated FastAPI test client, preserving real JWT and DB checks.
    def forward(route):
        request = route.request
        url = urlsplit(request.url)
        path = url.path + (f"?{url.query}" if url.query else "")
        headers = {
            key: value
            for key, value in request.headers.items()
            if key
            in {
                "authorization",
                "origin",
                "content-type",
                "access-control-request-method",
                "access-control-request-headers",
            }
        }
        response = stage2_client.request(request.method, path, headers=headers, content=request.post_data_buffer)
        outgoing = {
            key: value
            for key, value in response.headers.items()
            if key.startswith("access-control-") or key == "content-type"
        }
        route.fulfill(status=response.status_code, headers=outgoing, body=response.content)

    page.route("http://127.0.0.1:8100/api/v1/**", forward)
    page.set_viewport_size({"width": 1440, "height": 1010})
    page.goto("http://127.0.0.1:5174/login")
    page.get_by_label("Email address").fill(stage2_client.admin_email)
    page.get_by_label("Password", exact=True).fill(stage2_client.admin_password)
    page.get_by_role("button", name="Sign In", exact=True).click()
    page.get_by_role("link", name="Administration", exact=True).click()
    expect(page.get_by_role("heading", name="Administration", exact=True)).to_be_visible()
    expect(page.get_by_role("cell", name="Integration Admin", exact=True)).to_be_visible()
    path = Path(__file__).resolve().parents[3] / "artifacts" / "frontend-stage5b"
    path.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=path / "administration.png", full_page=True, animations="disabled")
