#!/usr/bin/env python3
"""
Start the local Docker-backed services for the Amazon Price Monitor.

Default mode starts PostgreSQL and Redis so you can run the API and frontend
from your host machine with the repo's local `.env` configuration.

Use --full-stack to run the main application services in Docker as well.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path


INFRA_SERVICES = ["db", "redis"]
FULL_STACK_SERVICES = ["db", "redis", "api", "frontend", "scheduler"]
DEFAULT_TIMEOUT_SECONDS = 180


def run_command(
    command: list[str],
    *,
    cwd: Path,
    capture_output: bool = False,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=capture_output,
        check=False,
    )
    if result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip() or "Command failed"
        raise SystemExit(f"{' '.join(command)}\n{message}")
    return result


def docker_compose(
    repo_root: Path,
    *args: str,
    capture_output: bool = False,
) -> subprocess.CompletedProcess[str]:
    return run_command(
        ["docker", "compose", *args],
        cwd=repo_root,
        capture_output=capture_output,
    )


def ensure_docker_available(repo_root: Path) -> None:
    if shutil.which("docker") is None:
        raise SystemExit("Docker is not installed or not on PATH.")
    docker_compose(repo_root, "version", capture_output=True)


def get_container_id(repo_root: Path, service: str) -> str:
    result = docker_compose(repo_root, "ps", "-q", service, capture_output=True)
    return result.stdout.strip()


def get_container_status(container_id: str, repo_root: Path) -> str:
    result = run_command(
        [
            "docker",
            "inspect",
            "--format",
            "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}",
            container_id,
        ],
        cwd=repo_root,
        capture_output=True,
    )
    return result.stdout.strip()


def wait_for_service(repo_root: Path, service: str, timeout_seconds: int) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        container_id = get_container_id(repo_root, service)
        if not container_id:
            time.sleep(2)
            continue

        status = get_container_status(container_id, repo_root)
        if status in {"healthy", "running"}:
            print(f"[ok] {service} is {status}")
            return
        if status in {"dead", "exited"}:
            raise SystemExit(f"Service '{service}' stopped unexpectedly with status '{status}'.")

        time.sleep(2)

    raise SystemExit(f"Timed out waiting for service '{service}' to become ready.")


def seed_database(repo_root: Path, full_stack: bool) -> None:
    print("Seeding demo data...")
    if full_stack:
        docker_compose(repo_root, "exec", "-T", "api", "python", "-m", "database.seed", "--force")
        return

    run_command([sys.executable, "-m", "database.seed", "--force"], cwd=repo_root)


def print_next_steps(full_stack: bool) -> None:
    print()
    print("PostgreSQL URL: postgresql+psycopg2://postgres:postgres@localhost:5432/amazon_monitor")
    print("Redis URL: redis://localhost:6379/0")
    print()
    if full_stack:
        print("Services are up in Docker.")
        print("API: http://localhost:8000")
        print("API Docs: http://localhost:8000/docs")
        print("Dashboard: http://localhost:3000")
        print()
        print("Stop everything with: docker compose down")
        return

    print("Infrastructure is ready for host-run development.")
    print("Start the API with: uvicorn api.fastapi_app:app --host 0.0.0.0 --port 8000 --reload")
    print("Start the frontend with: cd frontend && npm install && npm run dev")
    print()
    print("Stop infra with: docker compose stop db redis")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Start the local Docker services for the Amazon Price Monitor."
    )
    parser.add_argument(
        "--full-stack",
        action="store_true",
        help="Start the API, frontend, and scheduler in Docker too.",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Seed demo data after the services are ready.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Seconds to wait for each service to become ready (default: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    services = FULL_STACK_SERVICES if args.full_stack else INFRA_SERVICES

    ensure_docker_available(repo_root)

    print(f"Starting services: {', '.join(services)}")
    docker_compose(repo_root, "up", "-d", *services)

    for service in services:
        wait_for_service(repo_root, service, args.timeout)

    if args.seed:
        seed_database(repo_root, args.full_stack)

    print_next_steps(args.full_stack)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
