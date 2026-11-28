"""Test obciążeniowy trybu serwerowego (CLAUDE.md: 10 użytkowników równocześnie bez błędów).

Uruchomienie (poza pytest, locust nie jest zależnością aplikacji):
    uvx locust -f backend/tests/load/locustfile.py --host https://serwer:8443 \
        --users 10 --spawn-rate 2 --run-time 5m --headless
Konta testowe: zmienne LOAD_USERS="login1:haslo1,login2:haslo2,..." (członkowie Presidio-Users).
Dane testowe są fikcyjne (PESEL z sumą kontrolną, wymyślone nazwiska).
"""

import itertools
import os

from locust import HttpUser, between, task  # type: ignore[import-not-found]

TEXT = (
    "Wnioskodawca Jan Testowy, PESEL 44051401359, tel. 600 100 200, e-mail jan@example.com, "
    "zamieszkały przy ul. Polnej 3 w Gdańsku, wnosi o udostępnienie informacji publicznej. "
) * 25  # ok. 5 000 znaków

_accounts = itertools.cycle(
    tuple(a.split(":", 1)) for a in os.environ.get("LOAD_USERS", "").split(",") if ":" in a
)


class OfficeUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        login, password = next(_accounts)
        resp = self.client.post("/api/auth/login", json={"login": login, "password": password})
        resp.raise_for_status()
        self.client.headers["X-CSRF-Token"] = resp.json()["csrf"]
        self.profile_id = self.client.get("/api/profiles").json()[0]["id"]

    @task(3)
    def analyze_and_anonymize_text(self) -> None:
        body = {"text": TEXT, "profile_id": self.profile_id}
        detections = self.client.post("/api/text/analyze", json=body).json()["detections"]
        self.client.post("/api/text/anonymize", json=body | {"detections": detections})

    @task(1)
    def list_documents(self) -> None:
        self.client.get("/api/documents")
