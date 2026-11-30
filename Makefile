install:
	uv venv --python 3.12
	uv sync --extra docs --extra dev --extra simulation

rm-samples:
	rm -rf ihp/samples

dev: install
	curl -sf https://raw.githubusercontent.com/doplaydo/pdk-ci-workflow-public/main/templates/.pre-commit-config.yaml -o .pre-commit-config.yaml
	uv run pre-commit clean
	uv run pre-commit install

update-pre:
	pre-commit autoupdate

tech:
	python install_tech.py

vacask-models:
	python scripts/convert_vacask_models.py

test:
	uv run pytest -s

test-pex:
	uv run --extra dev --extra pex python -c "import gfpex.gfpex"  # fail here, not skip in pytest, if gfpex or a dependency is missing
	uv run --extra dev --extra pex pytest tests/test_pex_ihp.py -v

test-force: install
	uv run pytest -s --force-regen

test-gfp-projects:
	cd ihp-gdsfactory--sample-projects/ihp--public--project && uv run gfp test

git-rm-merged:
	git branch -D `git branch --merged | grep -v \* | xargs`

release:
	git push
	git push origin --tags

build:
	rm -rf dist
	pip install build
	python -m build

gmsh:
	sudo apt-get update
	sudo apt-get install -y python3-gmsh gmsh libglu1-mesa libxi-dev libxmu-dev libglu1-mesa-dev libosmesa6 libegl1

docs-clean:
	rm -rf docs/_build docs/palace_demo_cpw.md docs/palace_demo_microstrip.md docs/examples/

mask:
	python ubcpdk/samples/test_masks.py

docs-pdf:
	uv run python .github/write_cells.py
	cp CHANGELOG.md docs/changelog.md
	uv run mkdocs build -f mkdocs-pdf.yml

cells:
	uv run python .github/write_cells.py

cp-docs:
	cp README.md docs/index.md
	cp CHANGELOG.md docs/changelog.md
	mkdir -p docs/examples

notebooks:
	@if [ "$$(uname -s)" = "Linux" ]; then sudo apt-get install -y --no-install-recommends libglu1-mesa libgl1 libegl1 libosmesa6 2>/dev/null; fi
	@failed=0; \
	for notebook in \
		docs/palace_demo_cpw.ipynb \
		docs/palace_demo_microstrip.ipynb \
		examples/design_examples/spice_to_yml/spice_to_yml.ipynb \
		examples/design_examples/spice_and_gds_to_yml/spice_and_gds_to_yml.ipynb \
		examples/design_examples/ihp_160g_lna/design_data/factory/lna_notebook.ipynb; do \
		echo "Executing $$notebook"; \
		VTK_DEFAULT_RENDER_WINDOW_OFFSCREEN=1 uv run --extra docs --extra simulation jupyter nbconvert --to notebook --execute \
			--ExecutePreprocessor.timeout=600 \
			--output-dir /tmp/ihp-notebooks "$$notebook" || failed=1; \
	done; \
	exit $$failed
	uv run --extra docs jupyter nbconvert --to markdown \
		--output-dir docs \
		/tmp/ihp-notebooks/palace_demo_cpw.ipynb \
		/tmp/ihp-notebooks/palace_demo_microstrip.ipynb
	uv run python docs/hooks.py docs/palace_demo_cpw.md docs/palace_demo_microstrip.md
	mkdir -p docs/examples
	uv run --extra docs jupyter nbconvert --to markdown \
		--output-dir docs/examples \
		/tmp/ihp-notebooks/spice_to_yml.ipynb \
		/tmp/ihp-notebooks/spice_and_gds_to_yml.ipynb
	uv run python docs/hooks.py docs/examples/spice_to_yml.md docs/examples/spice_and_gds_to_yml.md
	uv run --extra docs jupyter nbconvert --to markdown \
		--output-dir docs/examples \
		--output lna_160ghz \
		/tmp/ihp-notebooks/lna_notebook.ipynb
	uv run python docs/hooks.py docs/examples/lna_160ghz.md
	# committed outputs: running it needs ngspice, PSP103, a drctesting checkout and gfpex (see the notebook)
	uv run --extra docs jupyter nbconvert --to markdown --embed-images \
		--output-dir docs/examples notebooks/inverter_design_tutorial.ipynb
	uv run python docs/hooks.py docs/examples/inverter_design_tutorial.md

docs: cp-docs cells notebooks
	uv run python .github/write_layer_stack.py
	uv run --extra docs zensical build -f docs/zensical.toml

docs-serve: cp-docs notebooks
	uv run python .github/write_layer_stack.py
	uv run --extra docs zensical serve -f docs/zensical.toml -a localhost:8080

update-changelog:
	claude -p "remove links and make a user friendly changelog from @CHANGELOG.md to @docs/changelog.md"

.PHONY: drc drc-sample doc docs docs-pdf build update-changelog notebooks test-pex
