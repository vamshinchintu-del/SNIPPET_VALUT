# Snippet Vault

Snippet Vault is a responsive Flask application for securely saving, organizing, searching, and sharing reusable code. Accounts and snippets are stored in SQLite; passwords are hashed and forms are protected with CSRF tokens.

## Requirements

- Python 3.10 or newer
- pip

## Install and run on Windows

From the project directory:

1. Create a virtual environment:

   ```powershell
   python -m venv .venv
   ```

2. Activate it:

   ```powershell
   .venv\Scripts\activate
   ```

3. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

4. (Recommended) Copy `.env.example` to `.env` and set `SECRET_KEY` to a unique random value. For example:

   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Set that value in `.env`. The app generates a temporary key if `SECRET_KEY` is not configured; sessions will not survive an application restart in that case.

5. Start the application:

   ```powershell
   python app.py
   ```

6. Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

SQLite tables and the database file are created automatically when the app starts. The default database is stored under Flask's `instance` folder.

## Features

- User registration, email/password login, logout, and editable profile.
- Secure password hashing, Flask-Login sessions, CSRF protection, and ownership checks.
- Create, view, edit, delete, copy, and favorite snippets.
- Private-by-default snippets and a public community library.
- Search across title, description, code, and language; filter by language/tag/favorites; sort newest or oldest.
- Syntax highlighting for Python, Java, JavaScript, C, C++, HTML, CSS, PHP, SQL, Bash, Go, Rust, TypeScript, and JSON.
- Dashboard stats, recent snippets, responsive dark interface, validation messages, and friendly error pages.

## Tests

Run the test suite from the project directory:

```powershell
python -m pytest
```

Tests use an isolated in-memory SQLite database.

## Configuration

Environment variables (or values in a local `.env` file):

- `SECRET_KEY`: Flask session and CSRF signing key. Set a stable, private value before deployment.
- `DATABASE_URL`: SQLAlchemy URL; defaults to `sqlite:///snippet_vault.db`.
- `COOKIE_SECURE`: set to `true` when serving over HTTPS. Leave `false` for local HTTP.

Highlight.js and web fonts are loaded from public CDNs, so syntax highlighting and remote fonts require internet access. The rest of the application runs locally.
