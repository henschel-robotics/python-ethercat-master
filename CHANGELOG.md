# Changelog

## Unreleased

### Added

- `EtherCATBus(pipeline_processdata=True)`: the ProcessData thread sends
  the frame and collects it at the start of the next cycle instead of
  waiting for it. SOEM busy-polls the adapter until the frame is back, so
  in the default mode most of the thread's CPU time is spent spinning.
  Inputs are one cycle older. Off by default.
- `EtherCATBus(processdata_timeout_us=...)`: receive timeout of the
  cyclic frame (default 10000, as before).

## 0.2.2

### Fixed

- `EtherCATBus.close()` now shuts down in a safe order: it stops the PDO
  Update and State Check threads, calls `safe_stop()` on every handle, lets
  the ProcessData thread send the zeroed outputs for a few cycles, requests
  INIT, then closes the adapter. Before, a final `pdo_update()` could write
  the last setpoint back after `safe_stop()`, and the slaves stayed in OP
  until their SM watchdog tripped.
- `GenericSlave.safe_stop()` also clears the stored setpoint, so it cannot
  be sent again after shutdown or a reconnect.
- A failed `open()` closes the master again. Before, every failed attempt
  left the pcap handle and the SOEM mutexes open.
- SOEM shim: SDO and FoE errors are raised in the thread that caused them.
  The call and the error-list drain run under the master lock and stale
  entries are discarded first. Before, an SDO abort could be raised in a
  concurrent caller, or make a later successful call fail. `reconfig()` and
  `recover()` also run under the lock.
- SOEM shim: CoE emergencies go to the callbacks of the slave that sent
  them, not to the slave that happened to be doing an SDO.
- `reset_timing_stats()` resets the statistics in place. Before, the
  cyclic loops kept writing to the old dict and `get_timing_stats()` stayed
  at zero after a reset.
- The ProcessData and PDO Update loops restart their schedule after a stall
  longer than one cycle instead of sending all missed cycles as a burst.

### Changed

- `close()` requests INIT for all slaves (waits up to 500 ms) and takes a
  few milliseconds longer.
- SOEM shim: SDO calls from several threads now run one after another.
  A long blocking SDO also delays slave recovery in the State Check thread.
- SOEM shim: input/output pointers and sizes are cached after
  `config_map()`. A cyclic read or write is now one native call instead of
  several (about 4 µs down to 0.8 µs per slave and cycle).
  `GenericSlave.pdo_update()` no longer reads the output image back to
  check its length.
