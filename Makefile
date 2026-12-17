# Convenience wrappers. Every target runs Docker Compose; nothing is installed on the host.
TEST := docker compose -p cognivue-test -f docker-compose.yml -f docker-compose.test.yml

.PHONY: up down reset logs seed test test-api test-web e2e observability

up:            ## Start the development stack on http://localhost:8080
	docker compose up -d --build

down:          ## Stop the development stack (keeps data)
	docker compose down

reset:         ## Stop and delete all development data
	docker compose down -v

logs:
	docker compose logs -f api web

seed:          ## Re-run the demo data seed
	docker compose run --rm seed

observability: ## Start with Prometheus, Grafana and Jaeger
	OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318 docker compose --profile observability up -d --build

test: test-api test-web e2e

test-api:
	$(TEST) run --rm --build api-test

test-web:
	$(TEST) run --rm --build web-test

e2e:
	mkdir -p e2e/artifacts && chmod 777 e2e/artifacts
	$(TEST) --profile e2e up --build --abort-on-container-exit --exit-code-from e2e e2e; \
	status=$$?; $(TEST) --profile e2e down -v; exit $$status
