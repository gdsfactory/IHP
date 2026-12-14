# gmsh's Linux wheel dlopens the system GLU library, and VTK (pyvista) needs EGL or
# OSMesa to render off-screen without a display; GitHub's ubuntu runners lack them.
install:
	uv venv --python 3.12
	uv sync --extra docs --extra dev --extra em
	@if [ "$$GITHUB_ACTIONS" = "true" ] && command -v apt-get >/dev/null 2>&1; then \
		sudo apt-get update -qq && sudo apt-get install -y -qq libglu1-mesa libegl1 libosmesa6; \
	fi

rm-samples:
	rm -rf ihp/sg13g2/samples

dev: install
	uv run pre-commit clean
	uv run pre-commit install

update-pre:
	pre-commit autoupdate

tech:
	python install_tech.py

vacask-models:
	python scripts/convert_vacask_models.py --flavour sg13g2
	python scripts/convert_vacask_models.py --flavour sg13cmos5l

# Compile the vendored Verilog-A sources to OSDI (ngspice and VACASK load them).
OSDI_MODULES = psp103/psp103 psp103/psp103_nqs r3_cmc/r3_cmc mosvar/mosvar cap_cmomi/cap_cmomi cap_cmomf/cap_cmomf

osdi:
	@command -v openvaf-r >/dev/null || { echo "openvaf-r not found"; exit 1; }
	@for fl in sg13g2 sg13cmos5l; do \
		va=ihp/$$fl/models/vacask/va; out=ihp/$$fl/models/vacask/osdi; \
		mkdir -p $$out; \
		for m in $(OSDI_MODULES); do \
			openvaf-r -D__NGSPICE__ -o $$out/$$(basename $$m).osdi $$va/$$m.va || exit 1; \
		done; \
	done

test:
	uv run pytest -s

test-force: install
	uv run pytest -s --force-regen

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
	rm -rf docs/_build docs/palace_demo_cpw.md docs/palace_demo_microstrip.md docs/palace_demo_*_files/ docs/examples/ docs/notebooks/*.md docs/notebooks/*_files/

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
	@if [ "$$(uname -s)" = "Linux" ]; then sudo apt-get update -qq && sudo apt-get install -y --no-install-recommends libglu1-mesa libgl1 libegl1 libosmesa6 2>/dev/null; fi
	@failed=0; \
	for notebook in \
		docs/palace_demo_cpw.ipynb \
		docs/palace_demo_microstrip.ipynb \
		docs/notebooks/die_showcase_sg13g2.ipynb \
		docs/notebooks/die_showcase_sg13cmos5l.ipynb \
		docs/notebooks/em_capacitance.ipynb \
		docs/notebooks/em_inductance.ipynb \
		examples/design_examples/spice_to_yml/spice_to_yml.ipynb \
		examples/design_examples/spice_and_gds_to_yml/spice_and_gds_to_yml.ipynb \
		examples/design_examples/ihp_160g_lna/design_data/factory/lna_notebook.ipynb; do \
		echo "Executing $$notebook"; \
		VTK_DEFAULT_RENDER_WINDOW_OFFSCREEN=1 uv run --extra docs --extra em jupyter nbconvert --to notebook --execute \
			--ExecutePreprocessor.timeout=600 \
			--output-dir /tmp/ihp-notebooks "$$notebook" || failed=1; \
	done; \
	exit $$failed
	uv run --extra docs jupyter nbconvert --to markdown \
		--output-dir docs \
		/tmp/ihp-notebooks/palace_demo_cpw.ipynb \
		/tmp/ihp-notebooks/palace_demo_microstrip.ipynb
	uv run python docs/hooks.py docs/palace_demo_cpw.md docs/palace_demo_microstrip.md
	uv run --extra docs jupyter nbconvert --to markdown \
		--output-dir docs/notebooks \
		/tmp/ihp-notebooks/die_showcase_sg13g2.ipynb \
		/tmp/ihp-notebooks/die_showcase_sg13cmos5l.ipynb \
		/tmp/ihp-notebooks/em_capacitance.ipynb \
		/tmp/ihp-notebooks/em_inductance.ipynb
	uv run python docs/hooks.py docs/notebooks/*.md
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

docs: cp-docs cells notebooks
	uv run python .github/write_layer_stack.py
	uv run --extra docs zensical build -f docs/zensical.toml

docs-serve: cp-docs notebooks
	uv run python .github/write_layer_stack.py
	uv run --extra docs zensical serve -f docs/zensical.toml -a localhost:8080

update-changelog:
	claude -p "remove links and make a user friendly changelog from @CHANGELOG.md to @docs/changelog.md"

.PHONY: drc drc-sample doc docs docs-pdf build update-changelog notebooks
