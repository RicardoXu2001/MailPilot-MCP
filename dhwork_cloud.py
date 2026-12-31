"""Single invocation by a DHwork cloud task. No daemon or exposed network port."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys
import time
from zoneinfo import ZoneInfo


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["probe", "init", "check", "run"])
    parser.add_argument("--job")
    parser.add_argument("--tz")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("Linux cloud session required")
    if args.action == "run":
        if not args.job or not args.tz:
            parser.error("run requires --job NAME --tz IANA_ZONE")
        ZoneInfo(args.tz)
        os.environ["TZ"] = args.tz
        time.tzset()
    elif args.execute or args.job or args.tz:
        parser.error("job options apply only to run")
    if args.action == "probe":
        import importlib.util
        print(json.dumps(dict(platform=sys.platform, python=sys.version.split()[0],
                              venv=bool(importlib.util.find_spec("venv")),
                              home_writable=os.access(Path.home(), os.W_OK),
                              graphical_session=bool(os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")))))
        return 0

    import local_storage as storage
    from cryptography.fernet import Fernet
    home = storage.HOME
    marker = home / "dhwork-probe.enc"
    if args.action == "init":
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not os.environ.get("MAILPILOT_KEY_FILE"):
            key = Path.home()/".config/mailpilot/storage.key"
            if not key.exists():
                if any(home.glob("*.enc")):
                    raise storage.Problem("RESTORE_ORIGINAL_KEY")
                key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with key.open("xb") as file:
                    file.write(Fernet.generate_key())
        if not marker.exists():
            data = storage.seal(secrets.token_hex(16).encode())
            with marker.open("xb") as file:
                file.write(data)
    ident = storage.unseal(marker.read_bytes()).decode()
    if args.action != "run":
        print(json.dumps(dict(storage_id=ident, python=sys.executable,
                              runner=str(Path(__file__).resolve()), data=str(home))))
        return 0

    import automation
    import gmail
    from outbox import Outbox
    box = Outbox(gmail.connect())
    results = automation.tick(box, execute=args.execute, only_job=args.job)
    print(json.dumps(dict(job=args.job, live=args.execute, zone=args.tz,
                          now=automation.current_time().isoformat(), results=results)))
    if not results:
        return 2
    return 0 if all(r.get("state") in ("SENT_VERIFIED", "ELIGIBLE") for r in results) else 1


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except Exception as exc:
        # No provider response, credential or message body in cloud task logs.
        err = str(exc) if type(exc).__name__ == "Problem" else type(exc).__name__
        print(json.dumps({"error": err}), file=sys.stderr)
        sys.exit(1)
