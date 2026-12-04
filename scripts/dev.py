#!/usr/bin/env python3
# ==============================================================================
# Local Development Script for NexaAI Workspace
# ==============================================================================
# Starts all services with hot reload for local development
# ==============================================================================

import argparse
import asyncio
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional


class DevEnvironment:
    """Manages local development environment."""

    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.processes: List[subprocess.Popen] = []
        self.running = False

    def run_command(self, cmd: List[str], cwd: Optional[Path] = None, 
                    env: Optional[dict] = None, background: bool = False) -> subprocess.Popen:
        """Run a command, optionally in background."""
        full_env = os.environ.copy()
        if env:
            full_env.update(env)
        
        if background:
            proc = subprocess.Popen(
                cmd,
                cwd=cwd or self.project_root,
                env=full_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            self.processes.append(proc)
            return proc
        else:
            result = subprocess.run(
                cmd,
                cwd=cwd or self.project_root,
                env=full_env,
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                print(f"Command failed: {' '.join(cmd)}")
                print(f"stdout: {result.stdout}")
                print(f"stderr: {result.stderr}")
                raise subprocess.CalledProcessError(result.returncode, cmd)
            return result

    def check_docker(self) -> bool:
        """Check if Docker is available."""
        try:
            self.run_command(["docker", "version"])
            self.run_command(["docker", "compose", "version"])
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    def check_env_file(self) -> bool:
        """Check if .env.development exists."""
        env_file = self.project_root / ".env.development"
        if not env_file.exists():
            print(f"Missing {env_file}. Copy from .env.example")
            return False
        return True

    def start_services(self, services: Optional[List[str]] = None) -> None:
        """Start Docker Compose services."""
        cmd = ["docker", "compose", "-f", "docker-compose.yml", "up", "--build", "-d"]
        if services:
            cmd.extend(services)
        self.run_command(cmd)
        print("Services started. Waiting for health checks...")

    def wait_for_health(self, timeout: int = 120) -> bool:
        """Wait for services to be healthy."""
        start = time.time()
        while time.time() - start < timeout:
            try:
                result = self.run_command([
                    "docker", "compose", "-f", "docker-compose.yml", 
                    "ps", "--format", "json"
                ])
                import json
                services = [json.loads(line) for line in result.stdout.strip().split('\n') if line]
                all_healthy = all(s.get("Health") == "healthy" for s in services)
                if all_healthy:
                    print("All services healthy!")
                    return True
            except Exception:
                pass
            time.sleep(5)
            print(".", end="", flush=True)
        print("\nTimeout waiting for health checks")
        return False

    def run_migrations(self) -> None:
        """Run database migrations."""
        print("Running database migrations...")
        self.run_command([
            "docker", "compose", "-f", "docker-compose.migrate.yml", 
            "run", "--rm", "migrate"
        ])
        print("Migrations completed!")

    def seed_demo_data(self) -> None:
        """Seed demo data."""
        print("Seeding demo data...")
        self.run_command([
            "docker", "compose", "exec", "-T", "backend",
            "python", "scripts/seed_demo.py"
        ])
        print("Demo data seeded!")

    def create_admin(self) -> None:
        """Create admin user."""
        print("Creating admin user...")
        self.run_command([
            "docker", "compose", "exec", "-T", "backend",
            "python", "scripts/bootstrap_admin.py"
        ])
        print("Admin user created!")

    def tail_logs(self, service: Optional[str] = None) -> None:
        """Tail service logs."""
        cmd = ["docker", "compose", "-f", "docker-compose.yml", "logs", "-f"]
        if service:
            cmd.append(service)
        try:
            subprocess.run(cmd, cwd=self.project_root)
        except KeyboardInterrupt:
            pass

    def stop(self) -> None:
        """Stop all services."""
        print("Stopping services...")
        self.run_command([
            "docker", "compose", "-f", "docker-compose.yml", "down"
        ])
        for proc in self.processes:
            proc.terminate()
        print("Services stopped.")

    def cleanup(self) -> None:
        """Clean up volumes and networks."""
        print("Cleaning up...")
        self.run_command([
            "docker", "compose", "-f", "docker-compose.yml", "down", "-v", "--remove-orphans"
        ])
        print("Cleanup complete.")


def main():
    parser = argparse.ArgumentParser(description="NexaAI Workspace Development Environment")
    parser.add_argument("command", choices=[
        "start", "stop", "restart", "logs", "migrate", 
        "seed", "admin", "cleanup", "status"
    ], help="Command to run")
    parser.add_argument("--services", nargs="+", help="Specific services to start")
    parser.add_argument("--follow", action="store_true", help="Follow logs after start")
    parser.add_argument("--no-build", action="store_true", help="Skip build")
    
    args = parser.parse_args()
    
    project_root = Path(__file__).parent.parent
    dev = DevEnvironment(project_root)
    
    # Handle signals
    def signal_handler(sig, frame):
        print("\nShutting down...")
        dev.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        if args.command == "start":
            if not dev.check_docker():
                print("Docker not available. Please install Docker and Docker Compose.")
                sys.exit(1)
            
            if not dev.check_env_file():
                sys.exit(1)
            
            print("Starting NexaAI Workspace development environment...")
            dev.start_services(args.services)
            
            if dev.wait_for_health():
                dev.run_migrations()
                print("\nDevelopment environment ready!")
                print("Frontend: https://localhost")
                print("Backend API: https://localhost/api")
                print("API Docs: https://localhost/docs")
                print("Mailpit: https://mailpit.localhost")
                print("Adminer: https://adminer.localhost")
                print("MinIO: https://minio.localhost")
                print("Flower: https://flower.localhost")
                
                if args.follow:
                    dev.tail_logs()
            else:
                print("Some services failed to start. Check logs with: python dev.py logs")
                sys.exit(1)
                
        elif args.command == "stop":
            dev.stop()
            
        elif args.command == "restart":
            dev.stop()
            dev.start_services(args.services)
            dev.wait_for_health()
            
        elif args.command == "logs":
            service = args.services[0] if args.services else None
            dev.tail_logs(service)
            
        elif args.command == "migrate":
            dev.run_migrations()
            
        elif args.command == "seed":
            dev.seed_demo_data()
            
        elif args.command == "admin":
            dev.create_admin()
            
        elif args.command == "cleanup":
            dev.cleanup()
            
        elif args.command == "status":
            dev.run_command(["docker", "compose", "-f", "docker-compose.yml", "ps"])
            
    except KeyboardInterrupt:
        print("\nInterrupted")
        dev.stop()
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()