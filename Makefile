.PHONY: run test bench lint format clean docker-build docker-run

UV := uv

run:
	$(UV) run python -m src.main

test:
	$(UV) run pytest

bench:
	$(UV) run python scripts/bench.py

lint:
	$(UV) run ruff check .
	$(UV) run mypy

format:
	$(UV) run ruff format .

clean:
	if exist .pytest_cache rmdir /s /q .pytest_cache
	if exist .mypy_cache rmdir /s /q .mypy_cache
	if exist .ruff_cache rmdir /s /q .ruff_cache

docker-build:
	docker build -t adversarial-market-agent:latest .

docker-run:
	docker run --rm adversarial-market-agent:latest

