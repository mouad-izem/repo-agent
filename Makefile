.PHONY: install test lint fix serve docker clean

install:
	pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check .

fix:
	ruff check --fix .

serve:
	repo-agent serve --path .

docker:
	docker compose up --build

clean:
	rm -rf build dist *.egg-info .pytest_cache .ruff_cache agent_output
