"""LinkedIn requests with the TLS fingerprint and headers of Chrome, like JobSpy already does for Indeed and Glassdoor."""
from jobspy.util import TLSRotating


class ChromeSession(TLSRotating):
    def __init__(self, proxies: list[str] | None = None, clear_cookies: bool = False) -> None:
        super().__init__(proxies)
        self.allow_redirects = True  # a posting page may redirect to its canonical address
        self.clear_cookies = clear_cookies

    def request(self, *args, **kwargs):
        if self.clear_cookies:
            self.cookies.clear()
        return super().request(*args, **kwargs)


def chrome_headers(headers: dict[str, str]) -> dict[str, str]:
    """Without the fixed user agent, which would contradict the fingerprint."""
    return {name: value for name, value in headers.items() if name.lower() != 'user-agent'}


def use_chrome_for_linkedin() -> None:
    import jobspy.linkedin as linkedin
    if linkedin.RequestsRotating is ChromeSession:
        return
    create = linkedin.create_session
    linkedin.RequestsRotating = ChromeSession
    linkedin.create_session = lambda session, scraper_input, headers=None: create(session, scraper_input, chrome_headers(headers or {}))
