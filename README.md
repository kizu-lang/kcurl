# kcurl

A standalone HTTP client written entirely in [Kizu](https://github.com/kizu-lang/kizu).
HTTP/1.1, HTTP/2, and HTTP/3 over QUIC v1. TLS 1.3 prefers the hybrid
post-quantum key exchange **X25519MLKEM768** by default.

**0 C source · 0 OpenSSL · 0 libcurl · 0 nghttp2 · 0 ngtcp2 · 0 zlib**

The optimized, stripped macOS arm64 executable is **1,265,560 bytes
(1.21 MiB)** and links only `/usr/lib/libSystem.B.dylib`. Protocols,
cryptography, X.509 validation, and compression come from Kizu's open-source
standard library. The OS supplies sockets, files, trust roots, and entropy.

This is a **curl-compatible subset**, with explicit limits below. Both the
MIT source and prebuilt 4-OS `v0.1.0` binaries are live today.

## Use

```sh
kcurl https://www.cloudflare.com/robots.txt
kcurl --http3-only -v https://www.cloudflare.com/cdn-cgi/trace
kcurl --http2 --json '{"hello":"world"}' https://example.com/api
kcurl -fsSL --compressed -o response.json https://example.com/data.json
kcurl --data-binary @upload.bin https://example.com/upload
kcurl -w '\n%{http_version} %{tls_group} %{time_total}s\n' https://www.google.com/robots.txt
```

Verbose output reports the **negotiated** HTTP version, ALPN, TLS cipher,
key exchange, and certificate subject/issuer common names. A server that
selects X25519 is reported as X25519. `--group x25519` explicitly selects
classical key exchange.

```text
* ALPN: server accepted h3
* TLSv1.3, cipher TLS_AES_128_GCM_SHA256, group X25519MLKEM768
* Server certificate: subject CN=www.cloudflare.com issuer CN=WE1
> GET /cdn-cgi/trace HTTP/3
< HTTP/3 200
```

## Install

Homebrew (macOS arm64, Linux amd64, Linux arm64):

```sh
brew install kizu-lang/tap/kcurl
```

Shell installer (SHA-256 verified):

```sh
curl -fsSL https://raw.githubusercontent.com/kizu-lang/kcurl/main/install.sh | sh
```

The POSIX installer supports macOS arm64, Linux amd64, and Linux arm64.
It verifies the archive against the release's `SHA256SUMS.txt` before installing
into `~/.local/bin`. Set `KCURL_VERSION=v0.1.0` to pin a release, or
`KCURL_INSTALL_DIR` to change the destination.

Windows x64, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/kizu-lang/kcurl/main/install.ps1 | iex
```

The Windows installer verifies SHA-256 and installs into
`%LOCALAPPDATA%\Programs\kcurl\bin`. Add that directory to your user PATH.
Both scripts can also be downloaded and inspected before execution.
Checksums detect corruption; they are distributed through the same GitHub
release as the archives, not through an independent signing channel.

## Supported options

| Purpose | Options |
| --- | --- |
| Request | `-X/--request`, repeated `-H/--header`, `-d/--data`, `--data-raw`, `--data-binary`, `--json`, `-G/--get`, `-I/--head` |
| Headers | `-A/--user-agent`, `-e/--referer`, `-u/--user` with Basic authentication; `-H 'Name:'` suppresses a default |
| Protocol | `--http1.1`, `--http2`, `--http2-prior-knowledge`, `--http3`, `--http3-only` |
| TLS | `--pqc`, `--group x25519mlkem768\|x25519`, `--cacert`, `-k/--insecure` |
| Address | `-4/--ipv4`, `-6/--ipv6`, repeated `--resolve HOST:PORT:ADDR` with numeric IPv4 or bracketed IPv6 destinations |
| Redirects | `-L/--location`, `--max-redirs` (default 30) |
| Compression | `--compressed` advertises and decodes gzip and deflate |
| Output | `-o/--output`, `-O/--remote-name`, `-i/--include`, `-D/--dump-header`, `-w/--write-out` |
| Diagnostics | `-v/--verbose`, `-s/--silent`, `-S/--show-error`, `-f/--fail`, `--fail-with-body` |
| Time | `--connect-timeout` (default 30 seconds), `-m/--max-time`; fractional seconds accepted, zero disables that limit |
| Help | `-h/--help`, `-V/--version` |

Bundled short flags (`-fsSL`, `-vI`), attached values (`-ofile`),
`--option=value`, `--option value`, and `--` are supported. One URL is
accepted per invocation. Multiple data arguments join with `&`; repeated
JSON arguments concatenate. `@file` and `@-` read files and stdin;
`--data-raw` treats `@` literally.

Write-out variables:

```text
http_code response_code http_version size_download num_redirects url_effective
remote_ip remote_port scheme tls_group tls_cipher alpn
time_namelookup time_connect time_appconnect time_starttransfer time_total
```

Write-out supports `\n`, `\r`, `\t`, `\\`, and `%%`. Unknown variables fail
with exit 2. `size_download` counts transferred body bytes before content
decoding. TLS fields are empty for plaintext. Timings are measured, in
seconds, from transfer start; on redirects they describe the final connection
at its cumulative elapsed time. QUIC connection establishment includes its
TLS handshake, so `time_connect` and `time_appconnect` share that completion
measurement. `time_starttransfer` records receipt of the complete response
head. Verbose output goes to stderr and write-out goes to stdout.

## Security and transfer policy

- Certificate verification is enabled by default, including hostname,
  validity, trust chain, key usage, extended key usage, and path-length checks.
  System roots are used unless `--cacert` supplies PEM roots. Only explicit
  `-k` / `--insecure` disables verification.
- Cross-origin redirects remove `Authorization`, `Proxy-Authorization`,
  `Cookie`, and an overridden `Host`. Credentials stay removed if a later
  redirect returns to the original origin.
- 301, 302, and 303 switch non-HEAD requests to GET and drop the body and its
  content headers. 307 and 308 preserve the method and replayable body.
  Redirects that require replaying stdin fail with exit 65.
- `--http3-only` uses QUIC exclusively. `--http3` may fall back to TCP only
  while establishing a connection, before any request or upload is sent.
  A failed request is never automatically replayed.
- Downloads and binary file/stdin uploads use 16 KiB application chunks.
  H2/H3 maintain bounded transport buffers in addition to those chunks.
  Bodies requiring in-memory assembly or decompression are capped at 16 MiB.
  Both the encoded and decoded compressed bodies are bounded.
- `-O` uses the original URL's final path component and rejects empty names,
  `.` / `..`, decoded slashes or backslashes, colons, and control characters.

Exit codes include 0 success, 2 CLI error, 3 invalid URL, 6 DNS failure,
7 connect failure, 22 HTTP failure with a fail option, 23 output failure,
26 upload-file failure, 28 timeout, 35 TLS/QUIC handshake failure,
60 certificate verification failure, 47 redirect limit, 56 transfer/protocol
failure, and 65 non-replayable redirect.

## Verification

Builds pin **official Kizu v0.33.1** archives and their exact SHA-256 digests.
This release contains the v0.33.0 compiler/std and fixes Windows release
packaging. Python 3, curl, and the platform linker are needed to build and run
the checks; they are not dependencies of the resulting executable.

```sh
scripts/check.sh
python3 -m venv .artifacts/live-env
.artifacts/live-env/bin/pip install curl-cffi==0.14.0
KCURL_LIVE_PYTHON="$PWD/.artifacts/live-env/bin/python" scripts/check.sh --live
```

The checks run lint, a no-comments source policy, 21 Kizu unit tests,
installer checksum tests, an optimized build, stripping, an OS-library
allowlist, and the loopback suite. The loopback servers are pure Kizu:
`std::http::listen_multiplexed`, `std::http::h2::Server`, and
`std::http::Server`; Python only launches processes and compares results.
The suite covers H1, h2c, TLS H1/H2, H3 with both groups, 512 KiB SHA-256
upload/download parity, streaming stdin, gzip/deflate, redirect methods and
credentials, self-signed certificate rejection, `--cacert`, `-k`, output,
metadata, address overrides, and deadlines.

The release workflow runs these checks on macOS arm64, Linux amd64, and
Linux arm64. It cross-builds Windows x64 with llvm-mingw, checks its import
table, and runs the executable, unit tests, loopback suite, and installer on
Windows. Pull requests and manual runs build artifacts without publishing;
only a `v*` tag publishes a release after every platform passes.

### Measured live parity

Recorded on 2026-12-11 using the stripped macOS arm64 binary. H1/H2 reference
bodies come from system curl; H3 uses curl_cffi 0.14.0 with HTTP/3-only.
Every cell compares complete body SHA-256 digests. Requested protocol and
actual negotiated metadata are recorded separately in
[`docs/verification.json`](docs/verification.json).

| URL | HTTP | Negotiated group | Bytes | kcurl / reference seconds | SHA-256 parity |
| --- | --- | --- | ---: | ---: | --- |
| `www.cloudflare.com/robots.txt` | 1.1 | X25519MLKEM768 | 1,099 | 0.074 / 0.068 | MATCH |
| `www.cloudflare.com/robots.txt` | 2 | X25519MLKEM768 | 1,099 | 0.069 / 0.055 | MATCH |
| `www.cloudflare.com/robots.txt` | 3 | X25519MLKEM768 | 1,099 | 0.090 / 0.144 | MATCH |
| `www.cloudflare.com/robots.txt` | 3 | X25519 | 1,099 | 0.090 / 0.059 | MATCH |
| `www.google.com/robots.txt` | 1.1 | X25519MLKEM768 | 12,526 | 0.089 / 0.044 | MATCH |
| `www.google.com/robots.txt` | 2 | X25519MLKEM768 | 12,526 | 0.169 / 0.079 | MATCH |
| `www.google.com/robots.txt` | 3 | X25519MLKEM768 | 12,526 | 0.096 / 0.065 | MATCH |
| `www.google.com/robots.txt` | 3 | X25519 | 12,526 | 0.076 / 0.168 | MATCH |
| `github.com/robots.txt` | 1.1 | X25519 | 30,190 | 0.099 / 0.061 | MATCH |
| `github.com/robots.txt` | 2 | X25519 | 30,190 | 0.076 / 0.054 | MATCH |
| `cloudflare-quic.com/` | 3 | X25519MLKEM768 | 125,959 | 0.258 / 0.079 | MATCH |
| `quic.aiortc.org/` | 3 | X25519MLKEM768 | 1,196 | 0.888 / 0.789 | MATCH |

These are individual network requests, not a controlled performance ranking.
DNS/cache state, network latency, and server load vary. The curl_cffi reference
measurement includes Python request overhead. No speedup claim is implied.

Cloudflare's `/cdn-cgi/trace` independently returned:

```text
http=http/3
tls=TLSv1.3
kex=X25519MLKEM768
```

### Footprint and linkage

| macOS file | Bytes | Dynamic libraries |
| --- | ---: | --- |
| stripped arm64 kcurl | 1,265,560 | `libSystem.B.dylib` only |
| `/usr/bin/curl` | 829,680 | `libcurl.4.dylib`, `libz.1.dylib`, `libSystem.B.dylib` |

The system curl file is universal; these file sizes exclude its shared
libraries and their OS TLS/HTTP2 dependencies. The Windows x64 cross-built
executable is 1,397,248 bytes and imports only Windows system DLLs.

Reproduce the footprint and linkage checks:

```sh
wc -c .artifacts/kcurl /usr/bin/curl
shasum -a 256 .artifacts/kcurl
otool -L .artifacts/kcurl
# Linux:
ldd .artifacts/kcurl
# Windows cross-build, with llvm-mingw's bin directory on PATH:
scripts/check.sh --cross-windows
```

### Current limits

- Kizu's HTTP/3 connection API hides the reason for a pre-confirmation close.
  A self-signed H3 server is rejected, but the exit code is 35 rather than the
  precise certificate code 60 used by H1/H2. kcurl never probes TCP to infer a
  certificate result under `--http3-only`.
- Cleartext `--http2` uses h2c prior knowledge, as does
  `--http2-prior-knowledge`; HTTP/1.1 Upgrade negotiation is not implemented.
  HTTPS `--http2` offers h2 and permits an HTTP/1.1 ALPN fallback. HTTPS prior
  knowledge requires h2.
- OS DNS resolution and blocking stdin/stdout/file operations cannot be
  interrupted by the network deadline. Deadlines are checked around those
  operations and enforced on network I/O.
- No proxy support, cookie jar, multipart forms, resumable downloads, URL
  globbing, multiple URLs, HTTP/0.9, TLS 1.2, session resumption, or Alt-Svc
  cache. A `Proxy-Authorization` header can be supplied, but does not configure
  a proxy.
- Certificate revocation/OCSP and fetching missing intermediates are outside
  this version's verification policy. PQC preference does not guarantee that
  a server supports the hybrid group.

Kizu publishes [Lean 4 proofs and TLA+ models](https://github.com/kizu-lang/kizu/tree/v0.33.1/spec)
for its language and standard-library foundation. Those artifacts do not
constitute a formal verification of kcurl itself.

## License

[MIT](LICENSE), Copyright (c) 2026 Kizu contributors. Public localhost test
keys are explained in [`tests/fixtures/README.md`](tests/fixtures/README.md).
