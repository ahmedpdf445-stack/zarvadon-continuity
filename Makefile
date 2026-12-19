.PHONY: test reproduce audit plan demo clean

test:
	python3 -m unittest discover -s tests -v

reproduce:
	python3 -m zarvadon_continuity reproduce --out evidence

audit:
	python3 -m zarvadon_continuity audit --inventory fixtures/inventory.example.json --out evidence/AUDIT.md

plan:
	python3 -m zarvadon_continuity plan --inventory fixtures/inventory.example.json --out evidence/EXIT_PLAN.md

demo:
	bash scripts/demo.sh

clean:
	rm -rf evidence/raw evidence/*.json evidence/*.md
