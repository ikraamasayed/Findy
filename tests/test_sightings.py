"""Sightings: a stranger can report one, and only the owner sees the contact."""

from tests.test_cases import post_case


def _code_of(client) -> str:
    private = post_case(client)
    return private.headers["location"].split("/c/")[-1]


def test_a_sighting_needs_no_account_and_reaches_the_owner(client):
    token = _code_of(client)
    response = client.post(
        "/cases/BAN-001/sightings",
        data={
            "area": "Khar",
            "note": "Behind the station, looked scared",
            "reporter_name": "Asha",
            "reporter_phone": "9000000001",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303

    owner = client.get(f"/c/{token}").text
    assert "Behind the station" in owner
    assert "9000000001" in owner
    assert "Asha" in owner


def test_the_sighting_does_not_leak_the_finders_phone_to_the_public_page(client):
    _code_of(client)
    client.post(
        "/cases/BAN-001/sightings",
        data={"area": "Khar", "note": "Saw the cat", "reporter_phone": "9000000001"},
        follow_redirects=False,
    )
    public = client.get("/cases/BAN-001").text
    assert "Saw the cat" not in public
    assert "9000000001" not in public


def test_an_unknown_area_is_refused(client):
    _code_of(client)
    response = client.post(
        "/cases/BAN-001/sightings",
        data={"area": "Atlantis"},
        follow_redirects=False,
    )
    assert response.status_code == 400


def test_owner_can_mark_the_case_reunited(client):
    token = _code_of(client)
    response = client.post(
        f"/c/{token}/status", data={"status": "reunited"}, follow_redirects=False
    )
    assert response.status_code == 303

    owner = client.get(f"/c/{token}").text
    assert "reunited" in owner
    assert "Reunited" in client.get("/cases/BAN-001").text


def test_a_reunited_case_leaves_the_missing_board(client):
    token = _code_of(client)
    client.post(f"/c/{token}/status", data={"status": "reunited"}, follow_redirects=False)
    assert "BAN-001" not in client.get("/").text
    assert "BAN-001" in client.get("/?status=reunited").text
