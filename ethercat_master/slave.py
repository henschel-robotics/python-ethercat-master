"""
EtherCAT Master — Generic Slave Handle
========================================

Ready-to-use slave handle for any EtherCAT device.  Exposes raw PDO
bytes via :attr:`input` / :attr:`output` and an optional callback for
custom per-cycle logic.

Usage::

    from ethercat_master import EtherCATBus, GenericSlave

    bus = EtherCATBus(adapter=r"\\Device\\NPF_{...}", cycle_time_ms=1)
    slave = GenericSlave(0)
    bus.register_slave(slave)
    bus.open()

    # read inputs
    print(slave.input.hex())

    # write outputs
    slave.output = bytes([0xFF])

    bus.close()
"""

from .pdo import configure_pdo_mapping


class GenericSlave:
    """Generic slave handle that works with any EtherCAT device.

    Implements the full slave-handle interface expected by
    :class:`~ethercat_master.EtherCATBus`.

    For devices with standard SII PDO mappings (e.g. Beckhoff terminals),
    set ``use_default_pdo=True`` (the default) to skip custom PDO
    configuration.  For devices that need explicit PDO assignments from
    ``ethercat_config.json``, set ``use_default_pdo=False``.

    Args:
        slave_index: EtherCAT slave position on the bus.
        use_default_pdo: If ``True``, keep the factory PDO mapping from
            the slave's SII EEPROM.  If ``False``, apply PDO indices
            from the bus config file.
        on_cycle: Optional callback ``fn(slave)`` invoked every PDO
            cycle after inputs are read.
    """

    __slots__ = (
        "_input",
        "_output",
        "_pysoem_slave",
        "_zero_output",
        "on_cycle",
        "slave_index",
        "use_default_pdo",
    )

    def __init__(self, slave_index, use_default_pdo=True, on_cycle=None):
        self.slave_index = slave_index
        self.use_default_pdo = use_default_pdo
        self.on_cycle = on_cycle
        self._pysoem_slave = None
        self._input = b""
        self._output = b""
        self._zero_output = b""

    @property
    def input(self) -> bytes:
        """Latest PDO input data (slave -> master)."""
        return self._input

    @property
    def output(self) -> bytes:
        """Current PDO output data (master -> slave)."""
        return self._output

    @output.setter
    def output(self, data: bytes):
        self._output = data

    def configure(self, pysoem_slave, rx_pdo=None, tx_pdo=None):
        """Called by EtherCATBus during config_init.  Stores the pysoem
        slave reference and optionally writes custom PDO mapping via SDO."""
        self._pysoem_slave = pysoem_slave
        if not self.use_default_pdo and (rx_pdo or tx_pdo):
            configure_pdo_mapping(pysoem_slave, rx_pdo=rx_pdo, tx_pdo=tx_pdo)

    def seed_tx(self, pysoem_slave):
        """Called once after config_map to initialise the output buffer
        with zeros so the slave receives valid data on the first cycle."""
        self._zero_output = bytes(len(pysoem_slave.output))
        self._output = self._zero_output
        pysoem_slave.output = self._output

    def pdo_update(self, master, reconnecting):
        """Internal callback — called automatically by EtherCATBus every
        cycle.  Reads and writes the _input and _output buffers."""
        pysoem_slave = self._pysoem_slave
        if reconnecting.is_set() or pysoem_slave is None:
            return
        self._input = pysoem_slave.input
        # seed_tx() runs after every (re)map and sized _zero_output to the
        # slave's output image, so this avoids reading the image back just
        # to learn its length.
        out = self._output
        if out and len(out) == len(self._zero_output):
            pysoem_slave.output = out
        if self.on_cycle:
            self.on_cycle(self)

    def safe_stop(self):
        """Called during bus shutdown.  Zeroes all outputs so the slave
        does not hold its last commanded state."""
        if self._pysoem_slave and len(self._pysoem_slave.output) > 0:
            out_len = len(self._pysoem_slave.output)
            if len(self._zero_output) != out_len:
                self._zero_output = bytes(out_len)
            self._pysoem_slave.output = self._zero_output
            # Drop the last setpoint too, so a later pdo_update() (or a
            # reconnect) cannot write it back to the slave.
            self._output = self._zero_output

    def on_reconnect(self, master):
        """Called after the bus recovers from a connection loss.
        Re-acquires the pysoem slave reference which may have changed."""
        self._pysoem_slave = master.slaves[self.slave_index]
