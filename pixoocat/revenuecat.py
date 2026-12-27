"""RevenueCat REST API v2: just the calls the watchface needs."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.revenuecat.com/v2"


class RevenueCatError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status        # the HTTP status, if RevenueCat answered at all


class RevenueCat:
    def __init__(self, api_key, project_id=None, currency="USD", timeout=20):
        self.api_key, self.project_id, self.currency, self.timeout = api_key, project_id, currency, timeout

    def _get(self, path, **params):
        url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {self.api_key}",
                                                   "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                return json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            raise RevenueCatError(f"GET {path} -> HTTP {e.code}: {detail}", e.code) from e
        except (OSError, ValueError) as e:
            raise RevenueCatError(f"GET {path} failed: {e}") from e

    def projects(self):
        """Needs the project_configuration:projects:read permission."""
        return self._get("/projects").get("items", [])

    def resolve_project(self):
        if not self.project_id:
            items = self.projects()
            if len(items) != 1:
                names = ", ".join(f"{p.get('name')} ({p.get('id')})" for p in items) or "none visible"
                raise RevenueCatError(f"set RC_PROJECT_ID in .env; projects for this key: {names}")
            self.project_id = items[0]["id"]
        return self.project_id

    def project_name(self):
        """The project's name, or "" if the key may not list projects."""
        try:
            return next((p.get("name") or "" for p in self.projects() if p.get("id") == self.resolve_project()), "")
        except RevenueCatError:
            return ""

    def apps(self):
        """The project's apps as [{id, name, type}]. Needs project_configuration:apps:read."""
        return self._get(f"/projects/{self.resolve_project()}/apps", limit=100).get("items", [])

    def overview(self):
        """{metric id: value}, e.g. mrr, revenue (28 days), active_subscriptions, active_trials."""
        data = self._get(f"/projects/{self.resolve_project()}/metrics/overview", currency=self.currency)
        return {m["id"]: m.get("value") for m in data.get("metrics", [])}

    def revenue(self, start, end):
        """Realtime gross revenue for the inclusive date range (dates as YYYY-MM-DD)."""
        data = self._get(f"/projects/{self.resolve_project()}/metrics/revenue",
                         start_date=start, end_date=end, currency=self.currency)
        return float(data["value"])


def short_name(name):
    """A project name cut down for the 64 pixel sale screen: "Tidepool: Surf Forecast" -> "TIDEPOOL"."""
    for cut in (":", " - ", " | ", " ("):
        name = name.split(cut)[0]
    return name.strip().upper()[:16]


class Projects:
    """One or more RevenueCat projects shown as one: every number is the sum over all of them.

    A RevenueCat secret key belongs to one project, so there is one client per key. If any project
    cannot be read the whole call fails: a partial sum would look like a refund, then like a sale.
    """

    def __init__(self, clients, names=()):
        self.clients = list(clients)
        self.names = [n.strip() for n in names]

    def revenue_parts(self, start, end):
        """{project id: revenue}, so a day's starting figure can be kept per project."""
        return {c.resolve_project(): c.revenue(start, end) for c in self.clients}

    def revenue(self, start, end):
        return round(sum(self.revenue_parts(start, end).values()), 2)

    def overview(self):
        total = {}
        for client in self.clients:
            for key, value in client.overview().items():
                if value is not None:
                    total[key] = round(total.get(key, 0) + value, 4)
                else:
                    total.setdefault(key, None)
        return total

    def labels(self):
        """[(project id, label for the sale screen)], one per key, in the order of the keys."""
        out = []
        for i, client in enumerate(self.clients):
            given = self.names[i] if i < len(self.names) else ""
            label = given.upper()[:16] or short_name(client.project_name()) or client.resolve_project()[:16].upper()
            out.append((client.resolve_project(), label))
        return out

    def app_labels(self):
        """{RevenueCat app id: label}, so a webhook sale can name its app. Empty with one project."""
        if len(self.clients) < 2:
            return {}
        labels = dict(self.labels())
        return {app["id"]: labels[client.resolve_project()] for client in self.clients for app in client.apps()}
