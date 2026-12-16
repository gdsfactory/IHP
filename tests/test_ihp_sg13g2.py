"""Smoke tests for the ``ihp.sg13g2`` flavour and the ``ihp`` shim."""

import subprocess
import sys

import ihp
import ihp.cells.fet_transistors
import ihp.sg13g2
import ihp.sg13g2.cells.fet_transistors


def test_sg13g2_pdk_activates() -> None:
    ihp.sg13g2.PDK.activate()
    assert len(ihp.sg13g2.PDK.cells) > 140


def test_shim_reexports_same_objects() -> None:
    assert ihp.PDK is ihp.sg13g2.PDK
    assert ihp.cells.fet_transistors is ihp.sg13g2.cells.fet_transistors


def test_routing_strategy_cross_sections_exist() -> None:
    pdk = ihp.sg13g2.PDK
    for name, strategy in pdk.routing_strategies.items():
        xs = strategy.keywords.get("cross_section")
        if isinstance(xs, str):
            assert xs in pdk.cross_sections, f"{name}: unknown cross_section {xs!r}"


def test_old_import_paths_resolve_to_flavour_modules() -> None:
    import ihp.import_pdk
    import ihp.lvs
    import ihp.lvs.rules
    import ihp.models.sax
    import ihp.pex
    import ihp.samples.die_showcase
    import ihp.sg13g2.import_pdk
    import ihp.sg13g2.lvs
    import ihp.sg13g2.models.sax
    import ihp.sg13g2.pex
    import ihp.sg13g2.samples.die_showcase
    from ihp.lvs import DEFAULT_LVS_CONFIG
    from ihp.pex import DEFAULT_PEX_RULES_CONFIG

    assert ihp.lvs is ihp.sg13g2.lvs
    assert ihp.lvs.rules is ihp.sg13g2.lvs.rules
    assert ihp.pex is ihp.sg13g2.pex
    # `ihp.models` (the attribute) is the SAX model dict, so compare the modules by name.
    assert sys.modules["ihp.models.sax"] is sys.modules["ihp.sg13g2.models.sax"]
    assert ihp.import_pdk is ihp.sg13g2.import_pdk
    assert ihp.samples.die_showcase is ihp.sg13g2.samples.die_showcase
    assert DEFAULT_LVS_CONFIG is ihp.sg13g2.lvs.DEFAULT_LVS_CONFIG
    assert DEFAULT_PEX_RULES_CONFIG is ihp.sg13g2.pex.DEFAULT_PEX_RULES_CONFIG


def test_import_ihp_stays_lazy() -> None:
    code = (
        "import sys, ihp; "
        "lazy = {'gflvs', 'gfpex', 'ihp.lvs', 'ihp.pex', 'ihp.samples'}; "
        "assert not lazy & set(sys.modules), lazy & set(sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
