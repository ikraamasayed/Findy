"""The feed's shape and the two small things the new shell added.

Nothing here checks how it looks - that is the screenshot pass - only that the
parts exist and that the controls do what they say.
"""

from tests.test_cases import post_case, sample_photo


def test_the_board_has_stories_and_a_post_per_case(client):
    post_case(client)
    page = client.get("/").text
    assert 'class="stories"' in page
    assert 'class="story"' in page
    assert 'class="post"' in page
    assert 'id="actions-BAN-001"' in page
    assert "Say what you saw" in page


def test_the_nav_offers_five_places_and_none_of_them_is_a_dead_link(client):
    page = client.get("/").text
    for href in ('href="/"', 'href="/found"', 'href="/cases/new"', 'href="/chats"', 'href="/me"'):
        assert href in page
    for path in ("/", "/found", "/cases/new", "/chats", "/me"):
        assert client.get(path).status_code == 200


def test_the_heart_counts_and_toggles_back(client):
    post_case(client)
    first = client.post("/cases/BAN-001/watch")
    assert first.status_code == 200
    assert "act on" in first.text
    assert ">1<" in first.text

    # The browser remembers, so the same tap again takes it back.
    again = client.post("/cases/BAN-001/watch")
    assert ">0<" in again.text


def test_the_heart_never_goes_below_zero(client):
    post_case(client)
    client.post("/cases/BAN-001/watch")
    client.post("/cases/BAN-001/watch")
    client.post("/cases/BAN-001/watch")
    page = client.get("/").text
    assert ">1<" in page


def test_your_cases_page_lists_what_this_browser_posted(client):
    post_case(client)
    page = client.get("/me").text
    assert "BAN-001" in page
    assert 'class="tile"' in page


def test_a_pasted_private_link_opens_the_case(client):
    post_case(client)
    page = client.get("/me").text
    assert "BAN-001" in page

    # /chats takes the link the owner saved and goes straight there.
    created = client.post("/cases", data={
        "name": "Billu", "species": "cat", "colour": "white", "pattern": "solid",
        "area": "Bandra West", "description": "white cat",
    }, follow_redirects=False)
    token = created.headers["location"].split("/c/")[1]
    opened = client.post("/chats", data={"link": f"http://testserver/c/{token}"}, follow_redirects=False)
    assert opened.status_code == 303
    assert opened.headers["location"] == f"/c/{token}"


def test_a_pasted_chat_link_opens_the_chat(client):
    post_case(client)
    posted = client.post("/cases/BAN-001/sightings", data={
        "area": "Bandra West", "note": "saw them near the market",
    }, follow_redirects=False)
    chat_path = posted.headers["location"]
    opened = client.post("/chats", data={"link": f"https://findy.example{chat_path}"}, follow_redirects=False)
    assert opened.headers["location"] == chat_path


def test_a_link_to_another_site_is_refused(client):
    opened = client.post("/chats", data={"link": "https://evil.example/c/abc"}, follow_redirects=False)
    assert opened.headers["location"] == "/chats?error=1"


def test_a_sighting_photo_is_only_for_the_owner(client):
    private = post_case(client)
    token = private.headers["location"].split("/c/")[-1]

    client.post(
        "/cases/BAN-001/sightings",
        data={"area": "Khar", "note": "near the market"},
        files={"photo": ("seen.jpg", sample_photo((180, 170, 160)), "image/jpeg")},
    )

    owner_view = client.get(f"/c/{token}").text
    assert f"/c/{token}/sightings/1/photo.jpg" in owner_view

    mine = client.get(f"/c/{token}/sightings/1/photo.jpg")
    assert mine.status_code == 200
    assert mine.headers["content-type"] == "image/jpeg"
    assert "private" in mine.headers["cache-control"]

    # A stranger's token opens nothing, and the public page never links it.
    assert client.get("/c/not-a-real-token/sightings/1/photo.jpg").status_code == 404
    assert "sightings/1/photo.jpg" not in client.get("/cases/BAN-001").text
