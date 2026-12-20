.PHONY: up down logs migrate seed-demo reset reset-demo backup restore test lint typecheck eval eval-live scrub-admin-password obs-up clean-repo

PYTHON ?= python

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100 app worker proxy

migrate:
	docker compose run --rm migrate

seed-demo:
	docker compose exec app python scripts/seed_demo.py --demo

reset:
	$(PYTHON) scripts/reset_all.py

reset-demo:
	$(PYTHON) scripts/reset_all.py --demo

backup:
	docker compose exec backup /usr/local/bin/backup.sh --once

restore:
	$(PYTHON) scripts/backup_restore_test.py

eval:
	$(PYTHON) evals/run.py --mode mock

eval-live:
	$(PYTHON) evals/run.py --mode live --model qwen3.5:9b --limit 6

lint:
	$(PYTHON) -m ruff check backend worker evals tests/unit scripts

typecheck:
	$(PYTHON) -m mypy backend

test:
	$(PYTHON) -m pytest tests/unit -q

scrub-admin-password:
	$(PYTHON) scripts/scrub_admin_password.py

obs-up:
	docker compose --profile obs up -d

clean-repo:
	$(PYTHON) scripts/clean_repo.py
