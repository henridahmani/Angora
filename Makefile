PY ?= python

.PHONY: brand install run test docker-build docker-run release clean

brand: ## Régénère le logo (SVG, PNG, ICO)
	$(PYTHON) packaging/brand/make_brand.py

install:
	$(PY) -m pip install -e ".[dev]"

run:
	$(PY) -m agora

test:
	$(PY) -m pytest -q

docker-build:
	docker build -t agora:latest .

docker-run:
	docker run --rm -p 8765:8765 -e AGORA_PASSWORD="$${AGORA_PASSWORD:-}" -v agora-data:/data agora:latest

# Archive unique prete a partager : code + visuels + packaging + historique Git
release:
	$(PY) tools/make_release.py

clean:
	rm -rf build dist .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
