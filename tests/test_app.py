import pytest

from app import create_app, db
from config import TestConfig
from models import Snippet, User


@pytest.fixture
def app():
    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, username="snippetdev", email="dev@example.com", password="strongpass123"):
    return client.post(
        "/register",
        data={
            "username": username,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )


def login(client, email="dev@example.com", password="strongpass123"):
    return client.post(
        "/login", data={"email": email, "password": password}, follow_redirects=True
    )


def create_snippet(client, title="Array helper", **overrides):
    data = {
        "title": title,
        "description": "A useful array utility",
        "language": "Python",
        "code": "def compact(items):\n    return [item for item in items if item]",
        "tags": "python, utility",
        "visibility": "private",
    }
    data.update(overrides)
    return client.post("/snippets/new", data=data, follow_redirects=True)


def test_registration_hashes_password_and_rejects_duplicate(client, app):
    response = register(client)
    assert response.status_code == 200
    assert b"Your vault is ready" in response.data
    with app.app_context():
        user = User.query.filter_by(email="dev@example.com").one()
        assert user.password_hash != "strongpass123"
        assert user.check_password("strongpass123")
    client.post("/logout")
    duplicate = client.post(
        "/register",
        data={
            "username": "different",
            "email": "dev@example.com",
            "password": "strongpass123",
            "confirm_password": "strongpass123",
        },
        follow_redirects=True,
    )
    assert b"already exists" in duplicate.data


def test_login_logout(client):
    register(client)
    client.post("/logout", follow_redirects=True)
    response = login(client)
    assert b"Overview" in response.data
    response = client.post("/logout", follow_redirects=True)
    assert b"You have been signed out" in response.data
    assert client.get("/dashboard").status_code == 302


def test_create_edit_delete_snippet(client, app):
    register(client)
    response = create_snippet(client)
    assert b"Array helper" in response.data
    with app.app_context():
        snippet = Snippet.query.one()
        snippet_id = snippet.id
    response = client.post(
        f"/snippets/{snippet_id}/edit",
        data={
            "title": "Updated helper",
            "description": "Updated description",
            "language": "JavaScript",
            "code": "const compact = items => items.filter(Boolean);",
            "tags": "js, utility",
            "visibility": "public",
        },
        follow_redirects=True,
    )
    assert b"Updated helper" in response.data
    with app.app_context():
        snippet = db.session.get(Snippet, snippet_id)
        assert snippet.language == "JavaScript"
        assert snippet.visibility == "public"
    response = client.post(f"/snippets/{snippet_id}/delete", follow_redirects=True)
    assert b"Snippet deleted" in response.data
    with app.app_context():
        assert db.session.get(Snippet, snippet_id) is None


def test_search_language_tag_and_sort(client):
    register(client)
    create_snippet(client, "Python mapper", tags="api, mapper")
    create_snippet(
        client,
        "JS formatter",
        language="JavaScript",
        description="Format the data",
        code="const format = value => value.trim();",
        tags="format, data",
    )
    create_snippet(client, "Rapid only", tags="rapid")
    response = client.get("/snippets?q=trim&language=JavaScript&tag=format")
    assert b"JS formatter" in response.data
    assert b"Python mapper" not in response.data
    response = client.get("/snippets?tag=api")
    assert b"Python mapper" in response.data
    assert b"Rapid only" not in response.data
    response = client.get("/snippets?sort=oldest")
    assert response.data.index(b"Python mapper") < response.data.index(b"JS formatter")
    response = client.get("/snippets?q=not-a-match")
    assert b"No matching snippets found" in response.data


def test_favorites_filter_and_toggle(client, app):
    register(client)
    create_snippet(client, "Favorite candidate")
    with app.app_context():
        snippet_id = Snippet.query.one().id
    client.post(f"/snippets/{snippet_id}/favorite")
    response = client.get("/snippets?scope=favorites")
    assert b"Favorite candidate" in response.data
    with app.app_context():
        assert db.session.get(Snippet, snippet_id).is_favorite is True
    client.post(f"/snippets/{snippet_id}/favorite")
    response = client.get("/snippets?scope=favorites")
    assert b"Nothing here yet" in response.data


def test_private_snippet_owner_and_public_access(app):
    owner = app.test_client()
    other = app.test_client()
    register(owner, "ownerdev", "owner@example.com")
    create_snippet(owner, "Owner private")
    with app.app_context():
        private_id = Snippet.query.one().id
    register(other, "otherdev", "other@example.com")
    assert other.get(f"/snippets/{private_id}").status_code == 404
    assert other.post(f"/snippets/{private_id}/delete").status_code == 404
    assert other.post(f"/snippets/{private_id}/edit").status_code == 404

    owner.post(
        f"/snippets/{private_id}/edit",
        data={
            "title": "Shared helper",
            "description": "",
            "language": "Python",
            "code": "print('hello')",
            "tags": "",
            "visibility": "public",
        },
    )
    assert other.get(f"/snippets/{private_id}").status_code == 200
    assert other.post(f"/snippets/{private_id}/delete").status_code == 404
    assert other.post(f"/snippets/{private_id}/favorite").status_code == 404
