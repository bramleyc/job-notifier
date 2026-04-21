.PHONY: install test build deploy

install:
	pip install -r requirements-dev.txt

test:
	python -m pytest -v

build: test
	sam build

deploy: build
	sam deploy --config-file samconfig.local.toml --no-fail-on-empty-changeset
