import mmap
from multiprocessing.connection import Connection, Pipe
import os
import queue
import socket
import struct
import threading
import time
from types import SimpleNamespace

import pytest

from openpilot.selfdrive.modeld import sunny_runner as runner, sunny_worker


@pytest.mark.parametrize('dims', [(1344, 760), (1928, 1208)])
@pytest.mark.parametrize('mode', ['native', 'legacy_usb', 'legacy_local', 'old_worker', 'full_peer', 'full_warp'])
def test_nv12_copy_contract(dims, mode):
  info = runner.get_nv12_info(*dims)
  stride, y, uv, size = info
  planes = stride * (y + uv)
  adapter = SimpleNamespace(nv12_info=info, frame_copy_size=planes,
                            is_native=mode not in ('legacy_usb', 'legacy_local'),
                            chestnut=mode == 'legacy_usb', warp_frame_size=size if mode == 'full_warp' else planes)
  if adapter.chestnut:
    adapter.frame_slots = {}
  count = sunny_worker.camera_bytes(adapter, size)
  model = object.__new__(runner.SunnyModelState)
  model.dims, model.stride, model.uv_offset, model.size = dims, stride, stride * y, size
  model.image_owner = SimpleNamespace(copy_size=size) if mode == 'full_peer' else None
  model._accept_layout(['nav_map'] if mode == 'old_worker' else {'views': ['nav_map'], 'camera_bytes': count})
  expected = planes if mode in ('native', 'legacy_usb') else size
  assert model.copy_size == expected and model.views == {'nav_map': None}
  with mmap.mmap(-1, 2 * size) as model.shared:
    frames = {name: SimpleNamespace(width=dims[0], height=dims[1], stride=stride, uv_offset=stride * y,
                                    data=bytes([i + 1]) * size) for i, name in enumerate(model.vision_input_names)}
    model.stage(frames)
    for i, name in enumerate(model.vision_input_names):
      offset = i * size
      assert model.shared[offset:offset+expected] == frames[name].data[:expected]
      assert model.shared[offset+expected:offset+size] == bytes(size-expected)
    frames['big_img'].data = frames['big_img'].data[:-1]
    with pytest.raises(ValueError):
      model.stage(frames)
    frames['img'].stride -= 1
    with pytest.raises(ValueError, match='layout'):
      model.stage(frames)


def test_invalid_nv12_contract_rejected():
  model = object.__new__(runner.SunnyModelState)
  model.dims = (1344, 760)
  info = runner.get_nv12_info(*model.dims)
  model.size = info[3]
  for count in (-1, 0, True, model.size - 1, model.size + 1, float(model.size)):
    with pytest.raises(ValueError, match='length'):
      model._accept_layout({'views': [], 'camera_bytes': count})
  with pytest.raises(ValueError, match='mismatch'):
    sunny_worker.camera_bytes(SimpleNamespace(nv12_info=info), model.size-1)


@pytest.fixture
def pair():
  parent, child = Pipe() if os.name == "nt" else socket.socketpair()
  model = object.__new__(runner.SunnyModelState)
  model.usbgpu = True
  model.connection, peer = (parent, child) if os.name == "nt" else (Connection(parent.detach()), Connection(child.detach()))
  model.responses = queue.SimpleQueue()
  reader = threading.Thread(target=runner.read_responses, args=(model.connection, model.responses), daemon=True)
  reader.start()
  model.process = None
  model.shared = mmap.mmap(-1, 8)
  model.dims, model.stride, model.uv_offset, model.size = (2, 1), 2, 2, 4
  model.key = 'test-big'

  def frame(number, prepare=False):
    buf = SimpleNamespace(data=bytes([number]) * 4, width=2, height=1, stride=2, uv_offset=2)
    return model.run(dict.fromkeys(model.vision_input_names, buf), {}, {}, prepare)

  try:
    yield model, peer, frame
  finally:
    model.close()
    peer.close()
    reader.join(2)
    assert not reader.is_alive()


def wait_for_reader(model):
  deadline = time.monotonic() + 2
  while model.responses.empty():
    assert time.monotonic() < deadline
    time.sleep(.001)


def test_tw_waits_for_first_projection_then_fails_closed(pair, monkeypatch):
  model, peer, _ = pair
  model.waiting_for_tw_projection = True
  model.projection_start = None
  zero = dict.fromkeys(model.vision_input_names, [[0.] * 3] * 3)
  now = [5.]
  monkeypatch.setattr(runner, 'time', SimpleNamespace(monotonic=lambda: now[0]))
  assert model.run({}, zero, {}, False) is None and not peer.poll()
  now[0] += 2
  with pytest.raises(TimeoutError, match='calibration'):
    model.run({}, zero, {}, False)
  assert model.shared is None


def test_prepare_frame_then_late_first_output(pair):
  model, peer, frame = pair
  peer.send((True, 'prepared'))
  assert frame(1, prepare=True) is None
  peer.recv()
  with pytest.raises(TimeoutError):
    frame(2)
  assert model.connection is model.shared is None


def test_unresponsive_startup_closes_before_reusing_buffers(pair):
  model, _, frame = pair
  with pytest.raises(TimeoutError):
    frame(1)
  assert model.connection is None


def test_worker_error_is_not_accepted(pair):
  model, peer, frame = pair
  peer.send((False, 'GPU fault'))
  wait_for_reader(model)
  with pytest.raises(RuntimeError, match='GPU fault'):
    frame(1)
  assert model.connection is None


def test_successful_first_output_keeps_runtime_timeout(pair):
  model, peer, frame = pair
  peer.send((True, 'valid'))
  assert frame(1) == 'valid'
  peer.recv()
  # A stalled worker can write the IPC header without delivering the prediction.
  if os.name == 'nt':
    sock = socket.socket(fileno=peer.fileno())
    try:
      sock.sendall(struct.pack('!i', 1024))
    finally:
      sock.detach()
  else:
    os.write(peer.fileno(), struct.pack('!i', 1024))
  with pytest.raises(TimeoutError):
    frame(2)
  assert model.connection is None


def test_watchdog_exit_is_distinct_from_a_corrupt_response(pair):
  model, peer, _ = pair
  peer.close()
  model.process = SimpleNamespace(poll=lambda: 78)
  try:
    with pytest.raises(RuntimeError, match='Chestnut power watchdog'):
      model.receive(1)
  finally:
    model.process = None


def test_corrupt_response_fails_immediately(pair):
  model, peer, frame = pair
  peer.send_bytes(b'not a prediction')
  with pytest.raises(RuntimeError, match='worker response failed'):
    frame(1)
  assert model.connection is None


def test_internal_model_never_uses_startup_grace(pair):
  model, _, frame = pair
  model.usbgpu = False
  with pytest.raises(TimeoutError):
    frame(1)
  assert model.connection is None


@pytest.mark.parametrize('elapsed,late', [(.034, False), (.036, True)])
def test_springbok_budget_includes_ipc_and_first_frame(pair, monkeypatch, elapsed, late):
  model, peer, frame = pair
  model.springbok, model.startup_grace_available = True, False
  now = iter([1., 1.005, 1.+elapsed])
  monkeypatch.setattr(runner, 'time', SimpleNamespace(monotonic=lambda: next(now)))

  def result(timeout):
    assert timeout == pytest.approx(.030)
    return 'fresh'
  model.receive = result
  if late:
    with pytest.raises(TimeoutError, match='35 ms'):
      frame(1)
    assert model.shared is None and model.drain_deadline is None
  else:
    assert frame(1) == 'fresh'
