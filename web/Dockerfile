# syntax=docker/dockerfile:1.7
# Cognivue web front end. Targets: dev, test, prod (default).
# The optional "build_ca" secret is only for builds behind a TLS-intercepting proxy.

ARG NODE_IMAGE=node:22-alpine
ARG NGINX_IMAGE=nginxinc/nginx-unprivileged:1.29-alpine

FROM ${NODE_IMAGE} AS deps
WORKDIR /app
RUN chown node:node /app
USER node
COPY --chown=node:node package.json package-lock.json ./
RUN --mount=type=secret,id=build_ca,uid=1000 \
    if [ -s /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    npm ci --no-audit --no-fund

# --- dev: Vite dev server; source is bind-mounted by docker-compose.override.yml ---
FROM deps AS dev
COPY --chown=node:node . .
EXPOSE 5173
CMD ["npm", "run", "dev"]

# --- test: typecheck, lint, unit tests -------------------------------------------
FROM deps AS test
COPY --chown=node:node . .
CMD ["npm", "run", "check"]

# --- build ------------------------------------------------------------------------
FROM deps AS build
COPY --chown=node:node . .
RUN npm run build

# --- prod: static files on unprivileged nginx ---------------------------------------
FROM ${NGINX_IMAGE} AS prod
# Pick up Alpine security fixes published after the base image was built.
USER root
RUN --mount=type=secret,id=build_ca \
    if [ -s /run/secrets/build_ca ]; then export SSL_CERT_FILE=/run/secrets/build_ca; fi; \
    apk upgrade --no-cache
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
