"""S11 of a Palace antenna run as a scikit-rf Network, and a feed/matching network around it in SAX.

Example::

    from ihp.sg13g2.models import models
    from tools.antenna.network import s11, with_matching

    antenna = s11("dipole/postpro")
    netlist = {
        "instances": {"L": {"component": "inductor", "settings": {"inductance": 50e-12}}, "ant": "antenna"},
        "connections": {"L,o2": "ant,o1"},
        "ports": {"o1": "L,o1"},
    }
    matched = with_matching(antenna, netlist)  # skrf.Network seen through the series inductor

The antenna is the SAX model ``"antenna"`` in the netlist (port ``o1``, ``o2``, ... like the PDK models); the
other components come from ``ihp.sg13g2.models`` (``capacitor``, ``inductor``, ``resistor``, ``straight``...).
The Network is handed to SAX as arrays (its S at its frequencies) and the circuit's S comes back the same way, all
referenced to 50 Ω like the PDK's SAX models.
"""

from __future__ import annotations

from pathlib import Path

import jax.numpy as jnp
import numpy as np
import sax
import skrf

from tools.palace.parse import read_s_parameters

__all__ = ["s11", "sax_model", "with_matching"]


def s11(output: str | Path) -> skrf.Network:
    """The one-port Network of lumped port 1 in a Palace output directory (its ``port-S.csv``)."""
    return read_s_parameters(Path(output) / "port-S.csv").s11


def sax_model(network: skrf.Network):
    """A SAX model of *network*: ports ``o1``, ``o2``, ...; S interpolated (real and imaginary parts) at ``f``.

    SAX keys are ``(input, output)``, so the key ``(a, b)`` carries ``S[b, a]``. Outside *network*'s band
    ``jnp.interp`` holds the end values (no extrapolation).
    """
    known = jnp.asarray(network.f)
    ports = [f"o{k}" for k in range(1, network.nports + 1)]

    def model(f=known) -> sax.SDict:
        f = jnp.asarray(f)
        return {
            (a, b): jnp.interp(f, known, network.s[:, j, i].real)
            + 1j * jnp.interp(f, known, network.s[:, j, i].imag)
            for i, a in enumerate(ports)
            for j, b in enumerate(ports)
        }

    return model


def with_matching(
    network: skrf.Network, netlist: dict, models: dict | None = None
) -> skrf.Network:
    """The Network of the SAX *netlist* with *network* as its ``"antenna"`` component, at *network*'s frequencies.

    *models* defaults to ``ihp.sg13g2.models``; the result's ports are the netlist's ``ports``, in that order.
    """
    if models is None:
        from ihp.sg13g2.models import models
    circuit, _ = sax.circuit(netlist, {**models, "antenna": sax_model(network)})
    matrix, port_map = sax.sdense(circuit(f=jnp.asarray(network.f)))
    order = [port_map[port] for port in netlist["ports"]]
    s = np.asarray(matrix)[:, order][:, :, order]
    return skrf.Network(frequency=network.frequency, s=s, z0=50.0)
