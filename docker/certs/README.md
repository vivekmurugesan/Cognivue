# Optional build-time CA bundle

`none.pem` is intentionally empty. If your network intercepts TLS (a corporate
proxy), point `BUILD_CA_BUNDLE` at a PEM bundle that includes the proxy's CA:

    BUILD_CA_BUNDLE=/path/to/ca-bundle.pem docker compose build

It is mounted as a BuildKit secret only while packages are installed and is
never stored in an image layer.
