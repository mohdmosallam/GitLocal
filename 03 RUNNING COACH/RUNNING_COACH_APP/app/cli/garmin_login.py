"""
Interactive first-time Garmin MFA login helper.
Run: python -m app.cli.garmin_login

Saves OAuth tokens to DATA_DIR/garth/ so subsequent app startups work without MFA.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _load_env() -> None:
    """Try to load .env from the project root."""
    try:
        from dotenv import load_dotenv
        root = Path(__file__).parent.parent.parent
        env_file = root / ".env"
        if env_file.exists():
            load_dotenv(str(env_file))
    except ImportError:
        pass


def main() -> int:
    _load_env()

    from app.config import DATA_DIR, GARTH_DIR, GARMIN_EMAIL, GARMIN_PASSWORD, reload_from_env
    reload_from_env()

    from app import config as cfg

    email = cfg.GARMIN_EMAIL
    password = cfg.GARMIN_PASSWORD

    if not email:
        email = input("Garmin email: ").strip()
        os.environ["GARMIN_EMAIL"] = email
    if not password:
        import getpass
        password = getpass.getpass("Garmin password: ")
        os.environ["GARMIN_PASSWORD"] = password

    if not email or not password:
        print("ERROR: Email and password required.", file=sys.stderr)
        return 1

    # Ensure data dirs exist
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    GARTH_DIR.mkdir(parents=True, exist_ok=True)

    try:
        import garminconnect
    except ImportError:
        print("ERROR: garminconnect not installed. Run: pip install garminconnect", file=sys.stderr)
        return 1

    try:
        garmin = garminconnect.Garmin(email, password)
        garmin_dir = str(GARTH_DIR)
        print(f"Logging in to Garmin Connect (tokens stored in {garmin_dir}) ...")
        garmin.login(tokenstore=garmin_dir)
        print("Login successful. Tokens saved.")
    except Exception as e:
        err = str(e)
        print(f"Login failed: {err}", file=sys.stderr)
        # Update sync state in DB
        try:
            from app.db import init_db, get_db
            init_db()
            with get_db() as conn:
                state = "NEEDS_MFA" if "mfa" in err.lower() or "two" in err.lower() else "SYNC_FAILED"
                conn.execute(
                    "UPDATE sync_state SET state=?, last_error=? WHERE id=1",
                    (state, err[:500]),
                )
                conn.execute(
                    "INSERT INTO sync_log (trigger, state_after, new_activities, message) "
                    "VALUES ('cli', ?, 0, ?)",
                    (state, err[:200]),
                )
        except Exception:
            pass
        return 1

    # Update sync state on success
    try:
        from app.db import init_db, get_db
        from datetime import datetime, timezone
        init_db()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with get_db() as conn:
            conn.execute(
                "UPDATE sync_state SET state='SYNC_OK', last_error=NULL, last_sync_utc=? WHERE id=1",
                (now,),
            )
            conn.execute(
                "INSERT INTO sync_log (trigger, state_after, new_activities, message) "
                "VALUES ('cli', 'SYNC_OK', 0, 'CLI login successful.')"
            )
        print("Sync state set to SYNC_OK.")
    except Exception as db_err:
        print(f"Warning: could not update sync state: {db_err}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
