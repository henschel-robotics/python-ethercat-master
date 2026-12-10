"""Unit tests for the ctypes SOEM shim error handling (no native calls)."""

import ctypes
import threading

import pytest

from ethercat_master import _soem


def _err(etype, slave, index=0x6000, abort=0x06020000):
    e = _soem._Error()
    e.etype, e.slave, e.index, e.abort_code = etype, slave, index, abort
    return e


class _FakeErrorList:
    def __init__(self, monkeypatch):
        self.items = []
        monkeypatch.setattr(_soem, "_ecm_pop_error", self.pop)

    def pop(self, _h, ref):
        if not self.items:
            return 0
        src = self.items.pop(0)
        dst = ref._obj
        for name, _ in _soem._Error._fields_:
            setattr(dst, name, getattr(src, name))
        return 1


def _master(n_slaves=2):
    m = _soem.Master.__new__(_soem.Master)
    m._h = None
    m._lock = threading.RLock()
    m._slaves = [_soem.Slave(m, i + 1) for i in range(n_slaves)]
    return m


def test_mbx_call_discards_stale_errors(monkeypatch):
    errs = _FakeErrorList(monkeypatch)
    m = _master()
    errs.items.append(_err(_soem._ERR_SDO, slave=1))  # left over from an earlier call
    assert m.slaves[0]._mbx_call(lambda *_: 1) == 1


def test_mbx_call_raises_own_sdo_abort(monkeypatch):
    errs = _FakeErrorList(monkeypatch)
    m = _master()

    def native(_h, pos):
        errs.items.append(_err(_soem._ERR_SDO, slave=pos, index=0x1234))
        return 0

    with pytest.raises(_soem.SdoError) as info:
        m.slaves[1]._mbx_call(native)
    assert info.value.slave_pos == 2
    assert info.value.index == 0x1234


def test_mbx_call_ignores_other_slaves_error_on_success(monkeypatch):
    errs = _FakeErrorList(monkeypatch)
    m = _master()

    def native(_h, _pos):
        errs.items.append(_err(_soem._ERR_SDO, slave=2))
        return 1

    assert m.slaves[0]._mbx_call(native) == 1


def test_mbx_call_wkc_error_without_error_entry(monkeypatch):
    _FakeErrorList(monkeypatch)
    m = _master()
    with pytest.raises(_soem.WkcError):
        m.slaves[0]._mbx_call(lambda *_: 0)


def test_emergency_routed_to_sending_slave(monkeypatch):
    errs = _FakeErrorList(monkeypatch)
    m = _master()
    got = {1: [], 2: []}
    m.slaves[0].add_emergency_callback(got[1].append)
    m.slaves[1].add_emergency_callback(got[2].append)

    def native(_h, _pos):
        errs.items.append(_err(_soem._ERR_EMERGENCY, slave=2))
        return 1

    m.slaves[0]._mbx_call(native)  # slave 1 asks, slave 2 sends the EMCY
    assert got[1] == []
    assert len(got[2]) == 1 and got[2][0].slave_pos == 2


# ---------------------------------------------------------------------------
# Cached IOmap layout (hot path)
# ---------------------------------------------------------------------------

class _FakeIOmap:
    """Stands in for the native IOmap/slave info of one slave."""

    def __init__(self, monkeypatch, in_n=4, out_n=3):
        self.inbuf = ctypes.create_string_buffer(b"\x01\x02\x03\x04"[:in_n], in_n)
        self.outbuf = ctypes.create_string_buffer(out_n)
        self.in_n, self.out_n = in_n, out_n
        self.calls = {"info": 0, "ptr": 0}
        monkeypatch.setattr(_soem, "_ecm_get_info", self.get_info)
        monkeypatch.setattr(_soem, "_ecm_inputs", self.inputs)
        monkeypatch.setattr(_soem, "_ecm_outputs", self.outputs)
        monkeypatch.setattr(_soem, "_ecm_config_map", lambda _h, _o: in_n + out_n)
        monkeypatch.setattr(_soem, "_ecm_pop_error", lambda _h, _ref: 0)

    def get_info(self, _h, _pos, ref):
        self.calls["info"] += 1
        ref._obj.ibytes, ref._obj.obytes = self.in_n, self.out_n
        return 1

    def inputs(self, _h, _pos):
        self.calls["ptr"] += 1
        return ctypes.addressof(self.inbuf)

    def outputs(self, _h, _pos):
        self.calls["ptr"] += 1
        return ctypes.addressof(self.outbuf)


def test_io_layout_cached_after_config_map(monkeypatch):
    io = _FakeIOmap(monkeypatch)
    m = _master(1)
    m.config_map()
    io.calls.update(info=0, ptr=0)

    s = m.slaves[0]
    for _ in range(100):
        assert s.input == b"\x01\x02\x03\x04"
        s.output = b"\xaa\xbb\xcc"
        assert s.output == b"\xaa\xbb\xcc"
    assert io.calls == {"info": 0, "ptr": 0}
    assert io.outbuf.raw == b"\xaa\xbb\xcc"


def test_io_layout_queried_before_config_map(monkeypatch):
    io = _FakeIOmap(monkeypatch)
    s = _master(1).slaves[0]
    assert s.input == b"\x01\x02\x03\x04"
    assert io.calls["info"] == 1


def test_output_length_still_validated(monkeypatch):
    _FakeIOmap(monkeypatch)
    m = _master(1)
    m.config_map()
    with pytest.raises(AttributeError):
        m.slaves[0].output = b"\x00"


def test_output_accepts_bytearray(monkeypatch):
    io = _FakeIOmap(monkeypatch)
    m = _master(1)
    m.config_map()
    m.slaves[0].output = bytearray(b"\x01\x02\x03")
    assert io.outbuf.raw == b"\x01\x02\x03"


def test_null_pointer_means_empty_image(monkeypatch):
    io = _FakeIOmap(monkeypatch)
    monkeypatch.setattr(_soem, "_ecm_inputs", lambda _h, _p: None)
    m = _master(1)
    m.config_map()
    assert m.slaves[0].input == b""
    assert io.calls["info"] == 1
