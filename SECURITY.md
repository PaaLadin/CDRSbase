# Security and privacy

CDRSbase is designed as a local catalogue. The desktop application does not send catalogue records, names, descriptions or archive locations to a remote service. It has no cloud synchronisation, telemetry or automatic media scanning.

## Data stored by the application

- The SQLite catalogue is stored in `C:\CDRSbase\База\catalog.db`.
- Backup copies are stored under `C:\CDRSbase\База\Резервные копии\`.
- Application logs are stored under `C:\CDRSbase\Логи\`.

The database is an ordinary SQLite file and is **not encrypted by CDRSbase**. Anyone who can access the Windows account or copy the database file may be able to read its contents. For sensitive or departmental records, use the organisation's approved Windows account controls, full-disk encryption (for example BitLocker where supported), access restrictions and backup procedures.

## Network access

The application itself is designed to work offline. The initial installer may download the official Python runtime from `python.org` if it is not already present. The installer verifies the downloaded executable against the SHA-256 value embedded in `INSTALL.bat` before running it.

## Reporting a vulnerability

Please do not publish security-sensitive details, real archive records, personal information or video materials in a public issue. Contact the repository owner privately through GitHub to coordinate a report. Include the affected version, Windows version, reproduction steps and relevant non-sensitive logs.

## Scope and limitations

CDRSbase is not a certified information-security product and does not claim compliance with any particular departmental or government security standard. Organisations must assess it against their own requirements before using it with restricted information.