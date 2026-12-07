"""One missing eGPU publication with rollback; never relabel an old prediction."""
import time

from openpilot.selfdrive.modeld.output_validation import NonFiniteModelOutput, validate_compiled_output


MAX_HOLD_SECONDS = .100


class RepeatedInvalidModelOutput(ValueError):
  pass


def _clear_amd_error_state(runtime):
  try:
    from tinygrad import Device
    dev = Device[getattr(runtime, "device", "AMD")]
    if hasattr(dev, "error_state"):
      dev.error_state.host.view(fmt="q")[0] = 0
  except Exception:
    pass


def _is_transient_amd_error(exc):
  return isinstance(exc, RuntimeError) and "AMD failed with 1" in str(exc)


class OutputRecovery:
  def __init__(self, runtime, count, report, clock=time.monotonic):
    self.runtime, self.count, self.report, self.clock = runtime, count, report, clock
    self.last_good = None
    self.failures = 0
    runtime.init_recovery_state()

  def _handle_transient_failure(self, exc, prefix="two consecutive invalid eGPU outputs"):
    self.failures += 1
    if self.failures >= 2:
      raise RepeatedInvalidModelOutput(f"{prefix}: {exc}") from exc
    if self.last_good is None or not 0 <= self.clock() - self.last_good <= MAX_HOLD_SECONDS:
      raise
    self.runtime.restore_recovery_state()
    if not 0 <= self.clock() - self.last_good <= MAX_HOLD_SECONDS:
      raise
    self.report("precompiledOutputHeld", consecutive=self.failures, error=str(exc))
    return None

  def run(self):
    try:
      result = self.runtime.run()
    except RuntimeError as exc:
      if not _is_transient_amd_error(exc):
        raise
      _clear_amd_error_state(self.runtime)
      return self._handle_transient_failure(exc, prefix="two consecutive transient AMD errors")

    try:
      validate_compiled_output(result, self.count)
    except NonFiniteModelOutput as exc:
      return self._handle_transient_failure(exc)

    self.runtime.save_recovery_state()
    self.last_good = self.clock()
    if self.failures:
      self.report("precompiledOutputRecovered", consecutive=self.failures)
    self.failures = 0
    return result
