#!/usr/bin/env python3
import argparse
import hashlib
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time
from urllib.parse import quote


ROOT = Path(__file__).resolve().parent.parent
CA = ROOT / "tests/fixtures/localhost.pem"
KEY = ROOT / "tests/fixtures/localhost-key.der"


class Server:
    def __init__(self, executable, mode, directory):
        self.log = open(directory / (mode + ".log"), "wb")
        self.process = subprocess.Popen(
            [str(executable), mode, str(CA), str(KEY)],
            stdout=subprocess.PIPE, stderr=self.log,
        )
        ready = queue.Queue()
        threading.Thread(target=lambda: ready.put(self.process.stdout.readline()), daemon=True).start()
        try:
            line = ready.get(timeout=15)
            self.tcp, self.udp = map(int, line.split())
        except Exception:
            self.close()
            raise RuntimeError(f"{mode} server did not announce its ports")

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process.stdout.close()
        self.log.close()


def run_suite(binary, server_binary, destination):
    checks = 0
    servers = []

    def server(mode):
        instance = Server(server_binary, mode, destination)
        servers.append(instance)
        return instance

    def run(*args, code=0, data=None, cwd=None):
        nonlocal checks
        result = subprocess.run(
            [str(binary), *map(str, args)], input=data,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=cwd, timeout=20,
        )
        checks += 1
        assert result.returncode == code, (
            f"exit {result.returncode}, expected {code}: {args}\n"
            f"stdout={result.stdout[:300]!r}\nstderr={result.stderr[-2000:]!r}"
        )
        return result

    try:
        plain = server("plain")
        second = server("plain")
        h2c = server("h2c")
        secure = server("pqc")
        classical = server("x25519")
        protocols = [
            ("h1", ["--http1.1"], f"http://127.0.0.1:{plain.tcp}", "1.1", ""),
            ("h2c", ["--http2-prior-knowledge"], f"http://127.0.0.1:{h2c.tcp}", "2", ""),
            ("tls-h1", ["--http1.1", "--cacert", CA, "-4"], f"https://localhost:{secure.tcp}", "1.1", "http/1.1"),
            ("tls-h2", ["--http2", "--cacert", CA, "-4"], f"https://localhost:{secure.tcp}", "2", "h2"),
            ("h3-pqc", ["--http3-only", "--cacert", CA, "-4"], f"https://localhost:{secure.udp}", "3", "h3"),
            ("h3-x25519", ["--http3-only", "--group", "x25519", "--cacert", CA, "-4"], f"https://localhost:{classical.udp}", "3", "h3"),
        ]
        payload = bytes(i % 251 for i in range(16384)) * 32
        expected_digest = hashlib.sha256(payload).hexdigest().encode()
        upload = destination / "upload.bin"
        upload.write_bytes(payload)
        for name, options, base, version, alpn in protocols:
            output = destination / f"{name}.bin"
            metadata = run(*options, "-sS", "-v", "-o", output, "-w",
                           "%{http_code}|%{http_version}|%{size_download}|%{tls_group}|%{tls_cipher}|%{alpn}", base + "/large")
            assert hashlib.sha256(output.read_bytes()).hexdigest().encode() == expected_digest, name
            fields = metadata.stdout.decode().split("|")
            assert fields[:3] == ["200", version, str(len(payload))], fields
            assert fields[5] == alpn, fields
            if alpn:
                expected_group = "X25519" if name.endswith("x25519") else "X25519MLKEM768"
                assert fields[3] == expected_group and fields[4] == "TLS_AES_128_GCM_SHA256", fields
                assert f"group {expected_group}".encode() in metadata.stderr
                assert b"subject CN=localhost issuer CN=localhost" in metadata.stderr
            else:
                assert fields[3:5] == ["", ""], fields
            digest = run(*options, "--data-binary", "@" + str(upload), base + "/digest")
            assert digest.stdout == expected_digest, (name, digest.stdout)
            without_length = run(*options, "-H", "Content-Length:", "--data-binary", "@" + str(upload), base + "/digest")
            assert without_length.stdout == expected_digest, name
            echoed = run(*options, "--data-binary", "@-", base + "/digest", data=payload)
            assert echoed.stdout == expected_digest, name
            for coding in ["gzip", "deflate"]:
                decoded = run(*options, "--compressed", base + "/" + coding)
                assert decoded.stdout == b"compressed response payload", (name, coding)
            head = run(*options, "-I", base + "/large")
            assert head.stdout.startswith(f"HTTP/{version} 200".encode())
            assert len(head.stdout) < 1000, name
            run(*options, "-f", base + "/error", code=22)
            failed = run(*options, "--fail-with-body", base + "/error", code=22)
            assert failed.stdout == b"teapot", name
            headers = destination / f"{name}.headers"
            included = run(*options, "-i", "-D", headers, base + "/hello")
            assert included.stdout.endswith(b"hello from Kizu")
            assert headers.read_bytes().startswith(f"HTTP/{version} 200".encode())
            print(f"PASS {name}: streaming 512 KiB upload/download, stdin, gzip/deflate, HEAD, output and metadata", flush=True)

        base = f"http://127.0.0.1:{plain.tcp}"
        auth = ["-u", "user:password", "-H", "Proxy-Authorization: proxy", "-H", "Cookie: session=test"]
        for status in [301, 302, 303, 307, 308]:
            response = run("-L", *auth, "-d", "a=1", base + f"/redirect/{status}")
            expected = b"GET||" if status in [301, 302, 303] else b"POST|a=1|"
            assert response.stdout.startswith(expected), (status, response.stdout)
            assert b"Basic dXNlcjpwYXNzd29yZA==|proxy|session=test|" in response.stdout
            other = quote(f"http://127.0.0.1:{second.tcp}/inspect", safe="")
            cross = run("-L", *auth, "-d", "a=1", base + f"/redirect/{status}?to={other}")
            assert b"Basic" not in cross.stdout and b"proxy" not in cross.stdout and b"session=test" not in cross.stdout
            run("-L", "--data-binary", "@-", base + f"/redirect/{status}", data=b"stdin",
                code=65 if status in [307, 308] else 0)
        run("-L", "--max-redirs", "2", base + "/loop", code=47)
        run("--http3-only", base + "/hello", code=56)
        fallback = run("--http3", "--connect-timeout", ".2", base + "/hello")
        assert fallback.stdout == b"hello from Kizu"
        assert run(base + "/chunked").stdout == b"chunk-onechunk-two"
        assert run("-G", "-d", "a=1", base + "/hello").stdout == b"hello from Kizu"
        work = destination / "remote"
        work.mkdir()
        run("-O", base + "/report.txt", cwd=work)
        assert (work / "report.txt").read_bytes() == b"hello from Kizu"
        run("-O", base + "/%2e%2e", cwd=work, code=23)
        run("-O", base + "/a%2fb", cwd=work, code=23)
        run("-o", destination / "missing" / "output", base + "/hello", code=23)
        resolved = run("--resolve", f"fixture.invalid:{plain.tcp}:127.0.0.1", "-4", "-o", os.devnull,
                       "-w", "%{remote_ip}|%{remote_port}|%{scheme}", f"http://fixture.invalid:{plain.tcp}/hello")
        assert resolved.stdout == f"127.0.0.1|{plain.tcp}|http".encode()
        for protocol, port in [("--http1.1", secure.tcp), ("--http2", secure.tcp), ("--http3-only", secure.udp)]:
            run(protocol, "-4", "--max-time", "3", f"https://localhost:{port}/hello", code=35 if protocol == "--http3-only" else 60)
            insecure = run(protocol, "-4", "-k", f"https://localhost:{port}/hello")
            assert insecure.stdout == b"hello from Kizu"
        slow = server("plain")
        started = time.monotonic()
        run("-m", ".05", f"http://127.0.0.1:{slow.tcp}/slow", code=28)
        assert time.monotonic() - started < 1.0
        print(f"PASS {checks} binary invocations; all five redirect statuses, cross-origin credentials, replay refusal, certificate policy, resolve and deadline", flush=True)
        return checks
    finally:
        for instance in reversed(servers):
            instance.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=ROOT / ".artifacts/kcurl")
    parser.add_argument("--server", type=Path, default=ROOT / ".artifacts/loopback-server")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="kcurl-loopback-") as directory:
        run_suite(args.binary.resolve(), args.server.resolve(), Path(directory))


if __name__ == "__main__":
    main()
