The localhost certificate and PKCS #8 private key are public, test-only
fixtures from the MIT-licensed Kizu TLS entropy tests. The certificate is
valid for `localhost` from November 2026 to November 2049. It is trusted
only when the loopback tests explicitly pass `--cacert`.

Source: [kizu-lang/kizu, tls_entropy_test.kizu](https://github.com/kizu-lang/kizu/blob/v0.33.1/lib/kizu/std/src/tls/internal/tls_entropy/tls_entropy_test.kizu).

Never use this public private key outside local tests.
