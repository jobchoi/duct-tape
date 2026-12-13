"""Screen addresses. /api, /download and /files stay at the root for installed agents."""
from fastapi import Request
from fastapi.responses import RedirectResponse

BASE = '/ducttape'


def keep_old_address(routes, path):
    """Old bookmarks and desktop shortcuts (/client#key=...) move to the new address.

    Location carries no fragment, so the browser keeps the original #key=... itself.
    """
    @routes.get(path)
    def moved(request: Request):
        query = '?' + request.url.query if request.url.query else ''
        return RedirectResponse(BASE + path + query, status_code=307)
