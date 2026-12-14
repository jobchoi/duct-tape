"""Short-lived server-side sessions; raw credentials never enter browser storage."""
import hashlib
import os
import secrets
import threading
import time

COOKIE = 'duct_admin_session'
HEADER = 'X-Duct-Tape-Request'
# Set by tailscaled for tailnet visitors. It deletes any client-supplied copy, and
# never sets it for public Funnel traffic. Safe only while this server is reachable
# solely through tailscaled (port published on 127.0.0.1).
TAILNET_USER = 'Tailscale-User-Login'
FUNNEL = 'Tailscale-Funnel-Request'


class AdminSessions:
    lifetime = 8 * 60 * 60

    def __init__(self):
        # Empty (default) keeps the administrator key mandatory everywhere.
        self.tailnet_users = {user.strip().lower() for user in
                              os.environ.get('DUCT_ADMIN_TAILNET_USERS', '').split(',') if user.strip()}
        self.entries = {}
        self.lock = threading.Lock()

    @staticmethod
    def digest(value):
        return hashlib.sha256(value.encode()).hexdigest()

    def issue(self):
        value = secrets.token_urlsafe(32)
        now = time.time()
        with self.lock:
            self.entries = {key: expires for key, expires in self.entries.items() if expires > now}
            self.entries[self.digest(value)] = now + self.lifetime
        return value

    def tailnet_owner(self, request):
        if request.headers.get(FUNNEL) is not None:
            return False
        return request.headers.get(TAILNET_USER, '').strip().lower() in self.tailnet_users

    def authenticated(self, request):
        # A cross-origin HTML form cannot supply this header. No CORS is enabled.
        if request.headers.get(HEADER) != '1':
            return False
        if self.tailnet_owner(request):
            return True
        value = request.cookies.get(COOKIE)
        if not value:
            return False
        with self.lock:
            expires = self.entries.get(self.digest(value), 0)
        return expires > time.time()

    def revoke(self, request):
        value = request.cookies.get(COOKIE)
        if value:
            with self.lock:
                self.entries.pop(self.digest(value), None)
