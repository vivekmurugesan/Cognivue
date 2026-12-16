# syntax=docker/dockerfile:1.7
# Browser end-to-end tests. The image version must match @playwright/test in package.json.
FROM mcr.microsoft.com/playwright:v1.66.0-noble
WORKDIR /e2e
COPY package.json package-lock.json ./
RUN --mount=type=secret,id=build_ca \
    if [ -s /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    npm ci --no-audit --no-fund
COPY . .
CMD ["npx", "playwright", "test"]
