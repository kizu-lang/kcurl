#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import time


FIELDS = ["http_code", "http_version", "size_download", "tls_group", "tls_cipher", "alpn",
          "time_namelookup", "time_connect", "time_appconnect", "time_starttransfer", "time_total"]
FORMAT = "|".join("%{" + field + "}" for field in FIELDS)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def reference(url, protocol, curl, directory):
    if protocol == "3":
        import curl_cffi
        from curl_cffi import CurlHttpVersion, requests
        started = time.perf_counter()
        response = requests.get(url, http_version=CurlHttpVersion.V3ONLY, timeout=20,
                                headers={"User-Agent": "kcurl/0.1.0", "Accept": "*/*", "Accept-Encoding": "identity"})
        return {"sha256": digest(response.content), "bytes": len(response.content),
                "http_code": response.status_code, "http_version": int(response.http_version),
                "elapsed_seconds": time.perf_counter() - started, "client": "curl_cffi " + curl_cffi.__version__}
    destination = directory / "reference.body"
    command = [curl, "--http1.1" if protocol == "1.1" else "--http2", "--max-time", "20", "-sS",
               "-A", "kcurl/0.1.0", "-o", str(destination), "-w", "%{http_code}|%{http_version}|%{time_total}", url]
    result = subprocess.run(command, capture_output=True, timeout=25)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip())
    status, version, elapsed = result.stdout.decode().split("|")
    body = destination.read_bytes()
    return {"sha256": digest(body), "bytes": len(body), "http_code": int(status), "http_version": version,
            "elapsed_seconds": float(elapsed), "client": curl}


def probe(binary, url, flags, directory):
    destination = directory / "kcurl.body"
    started = time.perf_counter()
    result = subprocess.run([str(binary), *flags, "-sS", "-v", "--connect-timeout", "8", "--max-time", "20",
                             "-o", str(destination), "-w", FORMAT, url], capture_output=True, timeout=25)
    wall = time.perf_counter() - started
    metadata = dict(zip(FIELDS, result.stdout.decode(errors="replace").split("|")))
    body = destination.read_bytes() if destination.exists() else b""
    return {"exit_code": result.returncode, "metadata": metadata, "sha256": digest(body), "bytes": len(body),
            "wall_seconds": wall, "error": result.stderr.decode(errors="replace").splitlines()[-1] if result.returncode else ""}, body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=Path(".artifacts/kcurl"))
    parser.add_argument("--report", type=Path, default=Path(".artifacts/live.json"))
    args = parser.parse_args()
    binary = args.binary.resolve()
    curl = os.environ.get("KCURL_REFERENCE_CURL", shutil.which("curl") or "curl")
    matrix = []
    for host in ["www.cloudflare.com", "www.google.com", "github.com"]:
        modes = [("1.1", "default", ["--http1.1"]), ("2", "default", ["--http2"])]
        if host != "github.com":
            modes += [("3", "default", ["--http3-only"]), ("3", "x25519", ["--http3-only", "--group", "x25519"])]
        for version, group, flags in modes:
            matrix.append((f"https://{host}/robots.txt", version, group, flags))
    for host in ["cloudflare-quic.com", "quic.aiortc.org"]:
        matrix.append((f"https://{host}/", "3", "default", ["--http3-only"]))
    report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "platform": platform.platform(),
              "binary_bytes": binary.stat().st_size,
              "kcurl_version": subprocess.check_output([str(binary), "--version"], text=True).splitlines(),
              "curl_version": subprocess.check_output([curl, "--version"], text=True).splitlines()[0],
              "sampling": "One request per parity cell; timing is not a controlled throughput benchmark.", "matrix": []}
    with tempfile.TemporaryDirectory(prefix="kcurl-live-") as temporary:
        directory = Path(temporary)
        for url, version, group, flags in matrix:
            result, _ = probe(binary, url, flags, directory)
            row = {"url": url, "requested_http": version, "requested_group": group, "kcurl": result}
            try:
                row["reference"] = reference(url, version, curl, directory)
                if result["exit_code"]:
                    row["result"] = "KCURL_FAILED"
                elif result["metadata"].get("http_version") != version:
                    row["result"] = "PROTOCOL_MISMATCH"
                elif result["sha256"] == row["reference"]["sha256"]:
                    row["result"] = "MATCH"
                else:
                    row["result"] = "BODY_DIFFERS"
            except Exception as failure:
                row["reference_error"] = str(failure)
                row["result"] = "REFERENCE_UNAVAILABLE"
            report["matrix"].append(row)
            print(f"{row['result']:22} HTTP/{version:3} {group:7} {url} group={result['metadata'].get('tls_group', '')} bytes={result['bytes']}", flush=True)
        trace, body = probe(binary, "https://www.cloudflare.com/cdn-cgi/trace", ["--http3-only"], directory)
        values = dict(line.split("=", 1) for line in body.decode(errors="replace").splitlines() if "=" in line)
        report["cloudflare_trace"] = {"kcurl": trace, "server": {name: values.get(name, "") for name in ["http", "tls", "kex"]}}
        print("Cloudflare confirmation:", report["cloudflare_trace"]["server"], flush=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    matches = sum(row["result"] == "MATCH" for row in report["matrix"])
    print(f"{matches}/{len(matrix)} byte-exact comparisons; report: {args.report}")
    expected_trace = {"http": "http/3", "tls": "TLSv1.3", "kex": "X25519MLKEM768"}
    return 0 if matches == len(matrix) and report["cloudflare_trace"]["server"] == expected_trace else 1


if __name__ == "__main__":
    raise SystemExit(main())
