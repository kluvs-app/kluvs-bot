.PHONY: help install test test-integration coverage coverage-html api-spec clean

# Environment variables
export ENV=dev
VENV = .venv
PYTHON = $(VENV)/bin/python3
PIP = $(VENV)/bin/pip
PYTHON_VERSION = $(shell cat .python-version)

help:
	@echo "--- Kluvs the Librarian: Command Shortcuts ---"
	@echo "install        : Create venv and install all dependencies"
	@echo "test           : Run tests using venv (Matches VS Code)"
	@echo "test-integration : Run the commands against a local Supabase (start it in kluvs-backend first)"
	@echo "coverage       : Run tests with terminal coverage report"
	@echo "run            : Run the bot using the virtual environment"
	@echo "api-spec       : Update the saved API spec from kluvs-api (REF=<sha|branch>, default main)"

$(VENV)/bin/activate: requirements.txt
	@echo "Creating virtual environment..."
	python$(PYTHON_VERSION) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	$(PIP) install coverage==7.18.1 flake8==7.5.0
	@touch $(VENV)/bin/activate

install: $(VENV)/bin/activate
	@echo "Environment is ready."

test: install
	$(PYTHON) -m unittest discover -v -s ./tests -p "test_*.py"

test-integration: install
	$(PYTHON) -m unittest discover -v -s ./tests/integration -p "test_*.py"

coverage: install
	$(PYTHON) -m coverage run --source=. -m unittest discover -s ./tests -p "test_*.py"
	$(PYTHON) -m coverage report -m

coverage-html: install
	$(PYTHON) -m coverage run --source=. -m unittest discover -s ./tests -p "test_*.py"
	$(PYTHON) -m coverage html
	@echo "Report generated: open htmlcov/index.html"

run: install
	$(PYTHON) main.py

clean:
	rm -rf __pycache__ */__pycache__ tests/__pycache__
	rm -rf $(VENV)
	rm -f .coverage coverage.xml
	rm -rf htmlcov/

api-spec:
	curl -fsSL https://raw.githubusercontent.com/kluvs-app/kluvs-api/$(or $(REF),main)/openapi.json -o api/openapi.json
