"""Start a local, self-contained demonstration and stop its services together."""
import argparse
import os
import subprocess
import sys
import webbrowser
from scripts.local_services import ROOT, check_ports, local_services, monitor


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=8013)
    parser.add_argument("--ui-port", type=int, default=8513)
    parser.add_argument("--check", action="store_true", help="Check both servers and the worker, then exit.")
    parser.add_argument("--next", action="store_true", help="Show the Next.js interface with fictional data.")
    args = parser.parse_args()
    if args.api_port == args.ui_port:
        parser.error("Choose two different ports.")
    check_ports(args.api_port, args.ui_port)
    if args.next and not (ROOT / "web" / "out" / "index.html").is_file():
        raise SystemExit("Run Build-Website.cmd before opening the Next.js demo.")

    data = ROOT / ".demo"
    data.mkdir(exist_ok=True)
    api = f"http://127.0.0.1:{args.api_port}"
    website = f"http://127.0.0.1:{args.ui_port}"
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{(data / 'interview-studio.db').as_posix()}",
               UPLOAD_DIR=str(data / "uploads"), API_BASE_URL=api, FRONTEND_BASE_URL=website,
               CORS_ORIGINS=website, STUDIO_MODE="demo", APP_ENV="development",
               STUDIO_LOCAL_AI_PORT="0", STUDIO_LOCAL_AI_TOKEN="",
               STUDIO_QUESTION_COUNT="5", STUDIO_SELECTION_THRESHOLD="7.0",
               EMAIL_MODE="console", REQUIRE_EMAIL_VERIFICATION="false",
               ATS_WEBHOOK_URL="", TRANSCRIPTION_URL="", LLM_BASE_URL="", LLM_API_KEY="",
               MODERATOR_INVITE_CODE="local-demo-moderator", PYTHONUNBUFFERED="1", COPILOT_WORKSPACE="demo")
    command = [sys.executable, "-m"]
    subprocess.run([*command, "scripts.seed_studio_demo"], cwd=ROOT, env=env, check=True)
    try:
        with local_services(env, args.api_port, args.ui_port, next_ui=args.next) as children:
            print(f"Demo ready at {website}  |  API docs at {api}/docs", flush=True)
            print("Choose Institute / company. Sign in as demo.recruiter@example.test with Studio-Demo-2026!")
            print("Open Interview studio. Press Ctrl+C in this terminal to stop all three services.")
            if not args.check:
                if args.next:
                    webbrowser.open(website)
                monitor(children)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
