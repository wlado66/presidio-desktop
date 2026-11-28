from fastapi.testclient import TestClient


def _profile(name: str = "Mój profil", **kw: object) -> dict[str, object]:
    return {"name": name, **kw}


def test_builtin_profiles_seeded(ready_client: TestClient) -> None:
    profiles = ready_client.get("/api/profiles").json()
    names = [p["name"] for p in profiles]
    assert "Pełna anonimizacja" in names
    assert all(p["builtin"] for p in profiles)


def test_crud(ready_client: TestClient) -> None:
    created = ready_client.post("/api/profiles", json=_profile(score_threshold=0.5))
    assert created.status_code == 201
    pid = created.json()["id"]
    updated = ready_client.put(f"/api/profiles/{pid}", json=_profile("Zmieniony"))
    assert updated.json()["name"] == "Zmieniony"
    assert ready_client.post("/api/profiles", json=_profile("Zmieniony")).status_code == 409
    assert ready_client.delete(f"/api/profiles/{pid}").status_code == 204
    assert ready_client.get(f"/api/profiles/{pid}").status_code == 404


def test_builtin_cannot_be_changed(ready_client: TestClient) -> None:
    builtin = ready_client.get("/api/profiles").json()[0]
    assert ready_client.delete(f"/api/profiles/{builtin['id']}").status_code == 409
    assert ready_client.put(f"/api/profiles/{builtin['id']}", json=_profile()).status_code == 409


def test_encryption_key_never_stored(ready_client: TestClient) -> None:
    body = _profile(default_operator={"type": "encrypt", "params": {"key": "1234567890123456"}})
    assert ready_client.post("/api/profiles", json=body).status_code == 422


def test_yaml_export_import_roundtrip(ready_client: TestClient) -> None:
    pid = ready_client.post(
        "/api/profiles", json=_profile("Eksport", allow_list=["Warszawa"], entities=["PL_PESEL"])
    ).json()["id"]
    exported = ready_client.get(f"/api/profiles/{pid}/export")
    assert exported.status_code == 200
    assert "Warszawa" in exported.text
    imported = ready_client.post(
        "/api/profiles/import", content=exported.text, headers={"Content-Type": "text/plain"}
    )
    assert imported.status_code == 201
    assert imported.json()["name"] == "Eksport (2)"
    assert imported.json()["entities"] == ["PL_PESEL"]


def test_import_rejects_garbage(ready_client: TestClient) -> None:
    resp = ready_client.post(
        "/api/profiles/import", content="- tylko\n- lista", headers={"Content-Type": "text/plain"}
    )
    assert resp.status_code == 400
