#!/usr/bin/env python3
"""Prepare and publish a verified FTP release."""
import argparse
from datetime import datetime, timezone
import ftplib
import hashlib
from pathlib import Path, PurePosixPath
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import urlopen
from uuid import uuid4


class ReleaseError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise ReleaseError(message)


def sha(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def local_sha(path):
    with path.open("rb") as stream:
        return sha(stream)


def safe_path(value):
    parts = value.split("/")
    require(all(p and p not in (".", "..") for p in parts)
            and not re.search(r"[\\\x00-\x1f\x7f]", value), "Ruta inválida")
    return PurePosixPath(value)


def excluded(path):
    for part in path.parts:
        name = part.lower()
        if (name.startswith(".") and name != ".htaccess") or re.search(
            r"(^|[._-])(backup|backups|secret|secrets|credential|credentials|password|passwd|private)([._-]|$)", name
        ):
            return True
        if name in {"node_modules", "src", "tests", "test", "docs", "coverage", "wp-config.php",
                    "package.json", "package-lock.json", "composer.json", "composer.lock",
                    "dockerfile", "makefile", "readme.md", "project-skills.json"} or name.endswith(
            (".log", ".bak", ".old", "~", ".sql", ".sqlite", ".db", ".zip", ".tar", ".gz", ".7z",
             ".pem", ".key", ".p12", ".pfx", ".map", ".ts", ".tsx", ".jsx", ".astro", ".md")
        ) or ".config." in name:
            return True
    return False


def release_paths(directory):
    for item in sorted(directory.iterdir()):
        yield item
        if not item.is_symlink() and item.is_dir() and not excluded(PurePosixPath(item.name)):
            yield from release_paths(item)


def sensitive(stream):
    pattern = re.compile(
        rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}|"
        rb"AKIA[A-Z0-9]{16}|github_pat_[A-Za-z0-9_]{20,}"
    )
    tail = b""
    while block := stream.read(1024 * 1024):
        if pattern.search(tail + block):
            return True
        tail = block[-128:]
    return False


def inventory(root, output, expected, php):
    require(output.is_relative_to(root) and output.is_dir(), "La salida debe existir dentro del proyecto")
    files, omitted = {}, []
    for item in release_paths(output):
        path = safe_path(item.relative_to(output).as_posix())
        if item.is_symlink() or excluded(path):
            omitted.append(path.as_posix())
        elif item.is_file():
            with item.open("rb") as stream:
                flagged = sensitive(stream)
            if flagged:
                omitted.append(path.as_posix())
            else:
                files[path.as_posix()] = local_sha(item)
    entry = "index.php" if php else "index.html"
    for name in [entry, *expected]:
        path = safe_path(name)
        candidates = (path.as_posix(), (path / entry).as_posix())
        require(any(candidate in files for candidate in candidates), f"Falta un archivo o ruta esperada: {name}")
    return files, omitted


def prepare(args, report):
    root = Path(args.project).resolve()
    require(root.is_dir(), "Proyecto inexistente")
    manifest = root / "package.json"
    package = json.loads(manifest.read_text()) if manifest.is_file() else {}
    require(isinstance(package, dict), "package.json debe contener un objeto")
    deps = set(package.get("dependencies") or {}) | set(package.get("devDependencies") or {})
    technology = "Astro" if "astro" in deps else "Node" if package else "PHP" if (
        (root / "index.php").exists() or (root / "composer.json").exists()) else "HTML"
    report.update(project=root.name, technology=technology)
    if args.build:
        require(args.mode == "dry-run", "Ejecutá el build únicamente al preparar el dry-run")
        env = {key: value for key, value in os.environ.items() if not key.startswith("DONWEB_FTP_")}
        result = subprocess.run(args.build, cwd=root, env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False)
        report["build_exit"] = result.returncode
        require(result.returncode == 0, "El build falló. Revisá el comando localmente")
    folder = args.output or ("dist" if technology == "Astro" else "." if technology == "HTML" else None)
    require(folder is not None, "Indicá --output para el artefacto de producción")
    candidate = root / folder
    output = candidate.resolve()
    require(output == candidate.absolute(), "Usá una ruta de salida canónica y sin enlaces")
    require(output != root or args.output == ".", "Confirmá --output . tras revisar un sitio en la raíz")
    files, omitted = inventory(root, output, args.expect, args.php)
    report.update(output=str(output), files=files, omitted=omitted)
    return output, files


def connect(args):
    require(args.host and re.fullmatch(r"[A-Za-z0-9.:-]+", args.host) and args.port
            and 1 <= args.port <= 65535 and args.remote and args.url,
            "Indicá host, puerto, directorio FTP y URL confirmados")
    require(args.remote.startswith("/"), "El directorio FTP debe ser absoluto")
    if args.remote != "/":
        safe_path(args.remote[1:])
    parsed = urlsplit(args.url)
    require(parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username
            and not parsed.password and not parsed.query and not parsed.fragment,
            "Indicá una URL HTTP(S) sin credenciales ni parámetros")
    user, password = (os.getenv("DONWEB_FTP_" + key) for key in ("USER", "PASSWORD"))
    require(user and password, "Configurá DONWEB_FTP_USER y DONWEB_FTP_PASSWORD fuera del repositorio")
    ftp = (ftplib.FTP_TLS(context=ssl.create_default_context(), timeout=60)
           if args.protocol == "ftps" else ftplib.FTP(timeout=60))
    try:
        ftp.connect(args.host, args.port)
        ftp.login(user, password)
        if args.protocol == "ftps":
            ftp.prot_p()
        enter(ftp, args.remote)
    except BaseException:
        ftp.close()
        raise
    return ftp


def enter(ftp, directory):
    ftp.cwd(directory)
    require(ftp.pwd() == directory, "PWD no coincide con el destino confirmado")


def fingerprint_remote(ftp, leaf):
    fingerprint = hashlib.sha256()
    ftp.retrbinary("RETR " + leaf, fingerprint.update)
    return fingerprint.hexdigest()


def remote_plan(ftp, root, files):
    listings = {}
    plan = {}
    for name, digest in files.items():
        parent, leaf = root, name.split("/")[-1]
        for part in name.split("/")[:-1]:
            if parent not in listings:
                enter(ftp, parent)
                listings[parent] = dict(ftp.mlsd())
            facts = (listings[parent] or {}).get(part)
            child = parent.rstrip("/") + "/" + part
            require(not facts or facts.get("type") == "dir", f"Tipo remoto incompatible: {part}")
            if not facts:
                listings[child] = None
            parent = child
        if parent not in listings:
            enter(ftp, parent)
            listings[parent] = dict(ftp.mlsd())
        facts = (listings[parent] or {}).get(leaf)
        if not facts:
            plan[name] = {"status": "new"}
            continue
        require(facts.get("type") == "file", f"Tipo remoto incompatible: {name}")
        enter(ftp, parent)
        previous = fingerprint_remote(ftp, leaf)
        plan[name] = {"status": "unchanged" if previous == digest else "modified", "previous": previous}
    return plan


def upload(ftp, root, output, files, plan, report):
    directories = {root}
    enter(ftp, root)
    for name in sorted(files, key=lambda n: (n in {"index.html", "index.php", ".htaccess"}, n)):
        if plan[name]["status"] == "unchanged":
            continue
        parent = root
        for part in name.split("/")[:-1]:
            child = parent.rstrip("/") + "/" + part
            if child not in directories:
                enter(ftp, parent)
                facts = dict(ftp.mlsd()).get(part)
                if facts is None:
                    ftp.mkd(part)
                else:
                    require(facts.get("type") == "dir", f"Tipo remoto incompatible: {part}")
                enter(ftp, child)
                directories.add(child)
            parent = child
        enter(ftp, parent)
        leaf = name.split("/")[-1]
        source = output / name
        require(source.resolve() == source, f"Cambió la ruta local: {name}")
        with source.open("rb") as stream, tempfile.TemporaryFile() as snapshot:
            while block := stream.read(1024 * 1024):
                snapshot.write(block)
            snapshot.seek(0)
            require(sha(snapshot) == files[name], f"Cambió el artefacto: {name}")
            snapshot.seek(0)
            facts = dict(ftp.mlsd()).get(leaf)
            previous = plan[name].get("previous")
            matches = (facts is None if previous is None else facts is not None
                       and facts.get("type") == "file" and fingerprint_remote(ftp, leaf) == previous)
            require(matches, f"Cambió el archivo remoto: {name}")
            report["in_progress"] = name
            ftp.storbinary("STOR " + leaf, snapshot)
        report["uploaded"].append(report.pop("in_progress"))


def verify(args, files, report, opener=urlopen):
    entry = "index.php" if args.php else "index.html"
    routes = {"": 200, **{name + ("/" if name not in files else ""): 200 for name in args.expect}}
    for name in files:
        suffix = PurePosixPath(name).suffix.lower()
        if suffix in {".css", ".js", ".mjs", ".avif", ".jpg", ".jpeg", ".png", ".webp", ".svg",
                      ".gif", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".xml", ".html",
                      ".mp4", ".webm", ".mp3", ".ogg", ".pdf", ".webmanifest"} or name == "robots.txt":
            routes[name] = 200
    routes["missing-release-" + uuid4().hex] = 404
    for name, expected in routes.items():
        url = args.url.rstrip("/") + "/" + quote(name)
        try:
            with opener(url, timeout=30) as response:
                status = response.status
                returned = urlsplit(response.geturl())
                origin = urlsplit(args.url)
                resource = name + entry if not name or name.endswith("/") else name
                expected_digest = files.get(resource) if not resource.endswith(".php") else None
                digest = sha(response) if expected_digest is not None else None
                correct = (returned.hostname == origin.hostname and
                           (origin.scheme != "https" or returned.scheme == "https") and
                           (digest == expected_digest))
        except HTTPError as error:
            with error:
                status = error.code
                correct = urlsplit(error.geturl()).hostname == urlsplit(args.url).hostname
        report["http"].append({"path": name, "status": status, "expected": expected, "ok": status == expected and correct})
    require(all(check["ok"] for check in report["http"]), "Falló la verificación HTTP")


def run(args, report):
    insecure = args.mode != "audit" and args.protocol == "ftp"
    if insecure:
        require(args.allow_insecure_ftp, "FTP sin cifrado bloqueado. Usá FTPS o autorizá la excepción con --allow-insecure-ftp.")
    output, files = prepare(args, report)
    if args.mode == "audit":
        return
    report["destination"] = {key: getattr(args, key) for key in ("protocol", "host", "port", "remote", "url")}
    if insecure:
        print("ADVERTENCIA: FTP sin cifrado. Las credenciales y los datos se transmiten en texto claro.", file=sys.stderr)
    with connect(args) as ftp:
        report["remote"] = remote_plan(ftp, args.remote, files)
        contract = [report["destination"], files, report["remote"], args.expect, args.replace, args.php,
                    os.getenv("DONWEB_FTP_USER")]
        approval = hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest()
        report["approval_id"] = approval
        report["replacement_required"] = [
            path for path, entry in report["remote"].items() if entry["status"] == "modified"
            and path not in args.replace
        ]
        if args.mode == "deploy":
            require(args.approve == approval, "Se requiere autorización explícita para el plan vigente")
            require(not report["replacement_required"], "Confirmá con --replace cada archivo propio que se reemplazará")
            upload(ftp, args.remote, output, files, report["remote"], report)
    if args.mode == "deploy":
        verify(args, files, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "dry-run", "deploy"))
    parser.add_argument("--project", default=".")
    parser.add_argument("--output")
    parser.add_argument("--php", action="store_true")
    parser.add_argument("--expect", action="append", default=[])
    parser.add_argument("--replace", action="append", default=[])
    parser.add_argument("--protocol", choices=("ftps", "ftp"), default="ftps")
    parser.add_argument(
        "--allow-insecure-ftp", action="store_true",
        help="Autoriza FTP sin cifrado si se elige --protocol ftp",
    )
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--remote")
    parser.add_argument("--url")
    parser.add_argument("--approve")
    parser.add_argument("--build", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    report = dict(date=datetime.now(timezone.utc).isoformat(), mode=args.mode, uploaded=[], http=[])
    try:
        run(args, report)
        report["status"] = "ok"
    except ReleaseError as error:
        report.update(status="failed", error=str(error))
    except (OSError, ValueError, *ftplib.all_errors) as error:
        report.update(status="failed", error=type(error).__name__)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report["status"] != "ok"


if __name__ == "__main__":
    raise SystemExit(main())
