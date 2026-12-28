# Same commands as dev.ps1, for Linux and macOS.
.PHONY: up down restart logs ps test lint e2e benchmark migrate check-gemini sample prod-up prod-down prod-user prod-backup
RUN = docker compose run --rm --no-deps api

PROD = docker compose -f docker-compose.prod.yml --env-file .env.prod

.env .env.prod:
	@while IFS= read -r line; do case "$$line" in *=change-me) echo "$${line%change-me}$$(openssl rand -hex 32)";; *) echo "$$line";; esac; done < $@.example > $@
	@echo "Created $@ with random secrets."

up: .env
	docker compose up -d --build --wait
	@echo "App: http://localhost:5173   API docs: http://localhost:8000/docs"
down:
	docker compose down
restart:
	docker compose restart api worker worker-blender
logs:
	docker compose logs -f --tail 100
ps:
	docker compose ps
test: .env
	docker compose run --rm --no-deps -e API_URL=http://api:8000 api pytest -n 6
lint:
	$(RUN) ruff check --no-cache .
e2e:
	cd frontend && npx playwright test
benchmark:
	$(RUN) python -m scripts.evaluate_benchmarks
migrate:
	docker compose run --rm migrate
check-gemini:
	$(RUN) python -m scripts.check_gemini
sample:
	$(RUN) python -m scripts.seed_database

# Production stack
prod-up: .env.prod
	$(PROD) up -d --build --wait
prod-down:
	$(PROD) --profile monitoring down
prod-user:
	$(PROD) exec api python -m scripts.create_user $(EMAIL)
prod-backup:
	sh deployment/infrastructure/backup.sh backups
