# Contributing to CDRSbase

Thank you for considering a contribution.

## Before opening a change

- Keep the application manual-first: do not add automatic disk scans or video parsing to the MVP without discussing the change first.
- Keep catalogue data local. Do not add analytics, telemetry, cloud sync or external API calls.
- Preserve the ability to describe physical storage locations in free text.
- Preserve whole-record sorting and the many-to-many relationship between videos and people.
- Keep Windows 10 compatibility in mind.
- Do not commit any real catalogue database, backup, personal information or video material.

## Tests

Run the database regression suite from the repository root:

```bat
python -m unittest discover -s tests -v
```

Add or update tests when changing database schema, sorting, filters, person links or backup/restore behaviour.

## Pull requests

Explain the user-facing change, list the tests you ran, and mention any Windows-only behaviour that could not be tested on your machine. Keep commits focused and avoid including generated runtime files or local archive data.