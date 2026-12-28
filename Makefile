# Same commands as dev.ps1, for Linux and macOS.
.PHONY: up down restart logs ps test lint e2e benchmark migrate check-gemini
RUN = docker compose run --rm --no-deps api

.env:
	@while IFS= read -r line; do case "$$line" in *=change-me) echo "$${line%change-me}$$(openssl rand -hex 32)";; *) echo "$$line";; esac; done < .env.example > .env
	@echo "Created .env with random secrets."

up: .env
	docker compose up -d --build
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
	$(RUN) pytest -n 6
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
