CDRSbase — LOCAL VIDEO ARCHIVE CATALOG
Version 1.0.0

QUICK INSTALL
1. Open the GitHub repository and choose Code > Download ZIP.
2. Extract the complete ZIP archive to any folder.
3. Run INSTALL.bat as Administrator.
4. The installer deploys the application to C:\CDRSbase, downloads the official Python runtime if required, verifies its SHA-256 hash, and creates a desktop shortcut.
5. Start CDRS Video Catalog from the desktop shortcut.

LOCAL DATA
Database: C:\CDRSbase\База\catalog.db
Backups:  C:\CDRSbase\База\Резервные копии\

The application is a manual catalogue. It does not scan disks, read or modify video files, or require a file path. The storage field accepts free text, including physical archive locations such as cabinet, shelf, tape or disc numbers.

The application itself works locally and has no cloud sync or telemetry. Internet is needed by INSTALL.bat only if it must download the official Python runtime from python.org; the installer verifies the SHA-256 hash before running it.

Press F1 inside the application for the built-in help.

See README.md for the full project description, features, privacy design, background and sources concerning Semen Dymov.
