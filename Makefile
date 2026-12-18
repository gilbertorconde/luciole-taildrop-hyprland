XDG_DATA_HOME ?= $(HOME)/.local/share
ACTION := $(XDG_DATA_HOME)/luciole/scripts/Send via Tailscale

.PHONY: test install uninstall

test:
	python3 -m unittest discover -s tests -v

install:
	install -Dm755 luciole_taildrop.py "$(ACTION)"

uninstall:
	rm -f -- "$(ACTION)"
