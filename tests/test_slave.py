"""Unit tests for ethercat_master.slave."""

import pytest

from ethercat_master.slave import GenericSlave


def test_generic_slave_slots():
    s = GenericSlave(0)
    assert s.slave_index == 0
    assert s.use_default_pdo is True
    assert s.on_cycle is None
    with pytest.raises(AttributeError):
        s.not_a_slot = 1


def test_generic_slave_input_output():
    s = GenericSlave(1)
    assert s.input == b""
    assert s.output == b""
    s.output = b"\xff"
    assert s.output == b"\xff"


def test_generic_slave_safe_stop_drops_last_setpoint():
    """After safe_stop a later pdo_update must not write the old setpoint back."""
    import threading

    class _Pys:
        def __init__(self):
            self.output = b"\x00\x00"
            self.input = b""

    pys = _Pys()
    s = GenericSlave(0)
    s.configure(pys)
    s.seed_tx(pys)
    s.output = b"\xff\xff"
    s.pdo_update(None, threading.Event())
    assert pys.output == b"\xff\xff"

    s.safe_stop()
    s.pdo_update(None, threading.Event())
    assert pys.output == b"\x00\x00"
