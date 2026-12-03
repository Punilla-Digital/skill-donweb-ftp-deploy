from argparse import Namespace
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import socket
from socketserver import StreamRequestHandler, TCPServer
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/deploy.py"


spec = importlib.util.spec_from_file_location("deploy", SCRIPT)
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class FTPDouble:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def cwd(self, directory):
        if directory != "/site":
            raise AssertionError(directory)

    def pwd(self):
        return "/site"

    def mlsd(self):
        for path in ("index.html", "robots.txt", "unrelated.html"):
            yield path, {"type": "file"}

    def retrbinary(self, command, callback):
        callback({"RETR index.html": b"previous", "RETR robots.txt": b"robots"}[command])


class ReadOnlyFTP(StreamRequestHandler):
    def respond(self, message):
        self.wfile.write(message.encode() + b"\r\n")

    def handle(self):
        self.respond("220 Local fixture")
        listener = None
        try:
            for line in self.rfile:
                command, _, value = line.decode().strip().partition(" ")
                self.server.commands.append(command)
                if command == "USER":
                    self.respond("331 Password required")
                elif command == "PASS":
                    self.respond("230 Logged in")
                elif command == "CWD":
                    self.respond("250 Directory found" if value == "/site" else "550 Missing")
                elif command == "PWD":
                    self.respond('257 "/site"')
                elif command == "TYPE":
                    self.respond("200 Type set")
                elif command == "PASV":
                    listener = socket.socket()
                    listener.bind(("127.0.0.1", 0))
                    listener.listen()
                    listener.settimeout(5)
                    port = listener.getsockname()[1]
                    self.respond(f"227 Entering Passive Mode (127,0,0,1,{port // 256},{port % 256})")
                elif command in {"MLSD", "RETR"}:
                    self.respond("150 Opening data")
                    data = (b"type=file; index.html\r\ntype=file; robots.txt\r\ntype=file; unrelated.html\r\n"
                            if command == "MLSD" else b"previous" if value == "index.html" else b"robots")
                    with listener.accept()[0] as connection:
                        connection.sendall(data)
                    listener.close()
                    listener = None
                    self.respond("226 Transfer complete")
                elif command == "QUIT":
                    self.respond("221 Goodbye")
                    return
                else:
                    self.respond("550 Read-only fixture")
        finally:
            if listener:
                listener.close()


@contextmanager
def server():
    with TCPServer(("127.0.0.1", 0), ReadOnlyFTP) as ftp:
        ftp.commands = []
        thread = Thread(target=ftp.serve_forever, daemon=True)
        thread.start()
        try:
            yield ftp
        finally:
            ftp.shutdown()
            thread.join()


class DeployTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dist = self.root / "dist"
        self.dist.mkdir()
        (self.root / "package.json").write_text('{"dependencies":{"astro":"*"}}')
        (self.dist / "index.html").write_text("home")
        (self.dist / "robots.txt").write_text("robots")
        (self.dist / ".env").write_text("ignored")
        (self.dist / "style.css").write_text("body {}")
        (self.dist / "link").symlink_to(self.dist / "index.html")
        (self.dist / "card").mkdir()
        (self.dist / "card" / "index.html").write_text("card")

    def run_cli(self, mode, *args, insecure=False):
        result = subprocess.run(
            [sys.executable, "-B", SCRIPT, mode, "--project", self.root, "--expect", "card", *args],
            env={**os.environ, "DONWEB_FTP_USER": "fixture", "DONWEB_FTP_PASSWORD": "fixture-only"},
            text=True, capture_output=True, check=False, timeout=15,
        )
        if insecure:
            self.assertIn("ADVERTENCIA: FTP sin cifrado", result.stderr)
        else:
            self.assertEqual(result.stderr, "")
        self.assertNotIn("fixture-only", result.stdout + result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_audit_excludes_and_checks_routes(self):
        code, report = self.run_cli("audit")
        self.assertEqual(code, 0)
        self.assertEqual(report["technology"], "Astro")
        self.assertEqual(report["omitted"], [".env", "link"])
        self.assertEqual(set(report["files"]), {"index.html", "style.css", "robots.txt", "card/index.html"})
        self.assertEqual(self.run_cli("audit", "--expect", "missing")[0], 1)

    def test_plain_ftp_is_blocked_before_build_or_connection(self):
        for mode in ("dry-run", "deploy"):
            with self.subTest(mode=mode):
                code, report = self.run_cli(mode, "--protocol", "ftp")
                self.assertEqual(code, 1)
                self.assertIn("--allow-insecure-ftp", report["error"])
                self.assertNotIn("destination", report)
                self.assertNotIn("build_exit", report)

    def test_default_ftps_and_explicit_insecure_exception(self):
        cases = [
            ([], "ftps", False),
            (["--allow-insecure-ftp"], "ftps", False),
            (["--protocol", "ftp", "--allow-insecure-ftp"], "ftp", True),
        ]
        for flags, protocol, insecure in cases:
            with self.subTest(flags=flags):
                argv = [str(SCRIPT), "dry-run", "--project", str(self.root), "--remote", "/site", *flags]
                stdout, stderr = StringIO(), StringIO()

                def connect(args):
                    self.assertEqual(args.protocol, protocol)
                    if insecure:
                        self.assertIn("credenciales y los datos se transmiten en texto claro", stderr.getvalue())
                    else:
                        self.assertEqual(stderr.getvalue(), "")
                    return FTPDouble()

                with (patch.object(sys, "argv", argv), patch.object(deploy, "connect", side_effect=connect) as remote,
                      redirect_stdout(stdout), redirect_stderr(stderr)):
                    self.assertFalse(deploy.main())
                remote.assert_called_once()
                self.assertEqual(json.loads(stdout.getvalue())["destination"]["protocol"], protocol)

    def test_dry_run_with_read_only_double(self):
        args = Namespace(
            mode="dry-run", project=str(self.root), output=None, build=None, expect=["card"],
            php=False, protocol="ftps", host="localhost", port=21, remote="/site",
            url="http://localhost", replace=[], approve=None,
        )
        result = {}
        with patch.object(deploy, "connect", return_value=FTPDouble()):
            deploy.run(args, result)
            self.assertEqual(result["remote"]["index.html"]["status"], "modified")
            self.assertEqual(result["remote"]["robots.txt"]["status"], "unchanged")
            self.assertEqual(result["remote"]["style.css"]["status"], "new")
            self.assertNotIn("unrelated.html", result["remote"])
            self.assertEqual(result["replacement_required"], ["index.html"])
            args.mode = "deploy"
            with self.assertRaisesRegex(deploy.ReleaseError, "autorización"):
                deploy.run(args, {})
            args.approve = result["approval_id"]
            with self.assertRaisesRegex(deploy.ReleaseError, "reemplazará"):
                deploy.run(args, {})

    def test_dry_run_reads_only_and_reports_changes(self):
        try:
            with socket.socket():
                pass
        except PermissionError:
            self.skipTest("el entorno restringe sockets TCP locales")
        with server() as ftp:
            args = ("--protocol", "ftp", "--allow-insecure-ftp", "--host", "127.0.0.1", "--port", str(ftp.server_address[1]),
                    "--remote", "/site", "--url", "http://127.0.0.1")
            code, report = self.run_cli("dry-run", *args, "--build", sys.executable, "-c", "pass", insecure=True)
            self.assertEqual(code, 0, report)
            self.assertEqual(report["build_exit"], 0)
            self.assertEqual(report["remote"]["index.html"]["status"], "modified")
            self.assertEqual(report["remote"]["robots.txt"]["status"], "unchanged")
            self.assertEqual(report["remote"]["style.css"]["status"], "new")
            self.assertNotIn("unrelated.html", report["remote"])
            self.assertEqual(report["replacement_required"], ["index.html"])
            self.assertEqual(self.run_cli("deploy", *args, "--approve", "stale", insecure=True)[0], 1)
            self.assertEqual(self.run_cli("deploy", *args, "--approve", report["approval_id"], insecure=True)[0], 1)
            self.assertFalse(set(ftp.commands) & {"STOR", "MKD", "DELE", "RMD"})

    def test_failed_build_stops_before_connection(self):
        code, report = self.run_cli("dry-run", "--build", sys.executable, "-c", "raise SystemExit(7)")
        self.assertEqual(code, 1)
        self.assertEqual(report["build_exit"], 7)
        self.assertNotIn("destination", report)


if __name__ == "__main__":
    unittest.main()
