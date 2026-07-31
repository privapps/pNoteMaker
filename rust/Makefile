.PHONY: build test check fmt clean install

CARGO ?= cargo

build:
	$(CARGO) build --release

test:
	$(CARGO) test

check:
	$(CARGO) clippy --all-targets -- -D warnings
	$(CARGO) fmt --check

fmt:
	$(CARGO) fmt

clean:
	$(CARGO) clean

install:
	$(CARGO) install --path . --locked
