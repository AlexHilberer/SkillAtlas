from jobspy.linkedin import LinkedIn
from jobspy.model import ScraperInput, Site

from app.pipeline import browser, linkedin_details


def linkedin_session():
    scraper = LinkedIn()
    scraper_input = ScraperInput(site_name=[Site.LINKEDIN])
    from jobspy.linkedin import RequestsRotating, create_session, headers
    return create_session(RequestsRotating(scraper_input.proxies, clear_cookies=True), scraper_input, headers), scraper


def test_linkedin_gets_a_chrome_session_without_the_fixed_user_agent():
    browser.use_chrome_for_linkedin()
    browser.use_chrome_for_linkedin()  # twice changes nothing
    session, _ = linkedin_session()
    assert isinstance(session, browser.ChromeSession) and session.allow_redirects is True
    assert 'Chrome/120' not in session.headers.get('user-agent', '')
    assert session.headers.get('accept-language') == 'en-US,en;q=0.9'


def test_cookies_are_dropped_before_every_request(monkeypatch):
    session = browser.ChromeSession([], clear_cookies=True)
    session.cookies.set('bcookie', 'x')
    sent = []
    monkeypatch.setattr(browser.TLSRotating, 'request', lambda self, *a, **kw: sent.append(dict(self.cookies)))
    session.request('GET', 'https://www.linkedin.com/')
    assert sent == [{}]


def test_the_page_fetcher_asks_for_the_chrome_session(monkeypatch):
    monkeypatch.setattr(linkedin_details, 'use_chrome_for_linkedin', lambda: asked.append(True))
    asked = []
    linkedin_details.jobspy_fetcher()
    assert asked == [True]
