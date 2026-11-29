# Acme Shop: login bypass — writeup

**Spoilers.** Unlocked after a solve or by an instructor.

The staff login builds its query by concatenating the form fields:

```sql
SELECT username, display_name, role FROM staff
WHERE username = '<username>' AND password_hash = '<sha256(password)>'
```

A username of `admin' -- ` closes the string and comments out the password check, so the query returns the
`admin` row and the app signs you in as the administrator. `/admin` then shows the flag.

A single quote alone (`'`) triggers a database error that the page echoes back — the hint that input reaches
the SQL unescaped.

**Fix** (the patched control): bound parameters —
`db.execute("... WHERE username = ? AND password_hash = ?", (username, hashed))`. The product search at
`/search` already does this, which is why scanners must not report it.
