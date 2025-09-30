.PHONY: install test lint format run

install:
pip install -r requirements.txt
ruff --version >/dev/null 2>&1 || pip install ruff

lint:
ruff check .

format:
black .

test:
pytest

run:
python main.py --from-file configs/seed_unis.txt
