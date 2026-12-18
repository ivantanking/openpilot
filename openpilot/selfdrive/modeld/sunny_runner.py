"""An isolated, version-pinned runtime with two shared camera buffers and one in-flight request."""
from contextlib import nullcontext
import mmap
from multiprocessing.connection import Connection
import os
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

from openpilot.common import sunny_models as catalog, openpilot10_models as op10
from openpilot.selfdrive.modeld.egpu_events import log_event
from openpilot.system.camerad.cameras.nv12_info import get_nv12_info

INFERENCE_TIMEOUT = .15  # unchanged for the local QCOM process
EXTERNAL_TIMEOUT = .035


def read_responses(connection, responses, stamp_pairs=False):
  # Connection.poll() signals the first bytes of a packet. A partial pickle
  # must not leave the driving loop blocked in recv() past its deadline.
  try:
    while True:
      ok, value = connection.recv()
      if stamp_pairs and ok and type(value) is tuple and len(value) == 2:
        # The parent timestamps complete replies. Never trust a worker clock
        # or infer completion from a readable socket header.
        value = (*value, time.monotonic_ns())
      responses.put((ok, value))
      if not ok:
        return
  except Exception as exc:
    responses.put((False, f'sunnypilot worker response failed: {exc!r}'))


class Sender:
  """Keep a partial socket write out of the selector's deadline path."""
  def __init__(self, model):
    self.requests = queue.Queue(maxsize=1)
    self.stopping = False
    self.worker = threading.Thread(target=self._write, args=(model.connection, model.responses), daemon=True, name='sunny-tx')
    self.worker.start()

  def _write(self, connection, responses):
    while (request := self.requests.get()) is not None:
      if self.stopping:
        return
      try:
        connection.send(request)
        if self.stopping:
          return
      except Exception:
        responses.put((False, 'sunnypilot model dispatch failed'))
        return

  def close(self):
    self.stopping = True
    try:
      self.requests.put_nowait(None)
    except queue.Full:
      # Finish the one outstanding write and exit without waiting for another request.
      pass


class SunnyModelState:
  frame_offset = 0
  springbok = False
  signal_shadow = None
  sampled_camera = False
  waiting_for_tw_projection = False
  held_output = False
  vision_input_names = ('img', 'big_img')

  def __init__(self, width, height, key, *, parked_test=False):
    entry = catalog.catalog()[key]
    self.usbgpu = entry['big']
    self.springbok = key == op10.SPRINGBOK
    if parked_test and not self.springbok:
      raise ValueError('Powered Park test only supported for Springbok')
    parked_args = ['--parked-test'] if parked_test else []
    self.startup_grace_available = self.usbgpu and not self.springbok
    self.drain_deadline = None
    # The selector remembers the chosen label. The worker and modelV2 report the model actually loaded.
    self.key = entry.get('source_key', key)
    self.sampled_camera = 'camera_view' in entry
    self.waiting_for_tw_projection = self.sampled_camera or key in op10.MODELS
    self.speed_width = entry.get('speed_width', 0)
    self.projection_start = None
    self.process = self.shared = self.connection = None
    self.stride, y_height, uv_height, self.size = get_nv12_info(width, height)
    if key in op10.MODELS:
      self.frame_offset = op10.HOST_HEADER
      self.size = self.stride * (y_height + uv_height)
    self.dims, self.uv_offset = (width, height), self.stride * y_height
    self.image_file = None
    self.image_owner = share_from
    if share_from is not None and (self.usbgpu or not share_from.usbgpu or share_from.image_file is None or
                                   self.dims != share_from.dims or self.size != share_from.size):
      raise ValueError('invalid shared camera source')
    try:
      with tempfile.TemporaryFile() as f:
        length = self.frame_offset + self.size * 2
        f.truncate(length)
        self.shared = mmap.mmap(f.fileno(), length)
        a, b = socket.socketpair()
        with a, b:
          self.connection = Connection(a.detach())
          self.process = subprocess.Popen([sys.executable, '-m', 'openpilot.selfdrive.modeld.sunny_worker', self.key,
                                           str(width), str(height), str(b.fileno()), str(f.fileno()), str(os.getpid()), *parked_args],
                                          pass_fds=(b.fileno(), f.fileno()))
        self.responses = queue.SimpleQueue()
        threading.Thread(target=read_responses, args=(self.connection, self.responses, export_images), daemon=True).start()
        self._accept_layout(self.receive(105))
        # The paired replay owns its two senders. A standalone USB worker
        # also needs bounded dispatch if its peer stops draining the socket.
        if self.usbgpu and not export_images:
          self.sender = Sender(self)
    except BaseException:
      self.close()
      raise

  def _accept_layout(self, ready):
    # Old workers report just the navigation inputs and need the full slot.
    views, count = (ready, self.size) if isinstance(ready, list) else (ready['views'], ready['camera_bytes'])
    stride, rows, uv_rows, size = get_nv12_info(*self.dims)
    if size != self.size or type(count) is not int or count not in (size, stride * (rows + uv_rows)):
      raise ValueError('unexpected worker frame length')
    self.views = dict.fromkeys(views)
    # The local worker stages one pair on behalf of both readers.
    self.copy_size = max(count, self.image_owner.copy_size) if self.image_owner is not None else count

  def receive(self, timeout):
    try:
      ok, result = self.responses.get(timeout=timeout)
    except queue.Empty:
      raise TimeoutError('sunnypilot model response timed out') from None
    if not ok:
      if str(result).startswith('sunnypilot worker response failed:') and self.process is not None and self.process.poll() == 78:
        raise RuntimeError('Chestnut power watchdog stopped worker')
      raise RuntimeError(result)
    return result

  def reset(self):
    self.connection.send('reset')
    self.receive(2)
    if self.sampled_camera or self.frame_offset:
      self.waiting_for_tw_projection = True
      self.projection_start = None

  def run(self, bufs, transforms, inputs, prepare_only):
    try:
      started = time.monotonic() if self.springbok else None
      if self.waiting_for_tw_projection:
        # modeld initializes both transforms to zero before the first calibration message.
        if not all(np.any(transforms[k]) for k in self.vision_input_names):
          if self.projection_start is None:
            self.projection_start = time.monotonic()
          if time.monotonic() - self.projection_start >= 2.:
            raise TimeoutError('Selected model missing camera calibration')
          return None
        self.waiting_for_tw_projection = False
      if self.drain_deadline is not None:
        if time.monotonic() >= self.drain_deadline:
          raise TimeoutError('sunnypilot eGPU startup inference timed out')
        try:
          self.receive(0)  # Propagate worker errors; discard the old frame's prediction.
        except TimeoutError:
          return None  # The worker still owns both shared camera buffers.
        self.drain_deadline = None
        prepare_only = True  # Advance history on the current cameras before publishing.
      for i, key in enumerate(self.vision_input_names):
        buf = bufs[key]
        if (buf.width, buf.height) != self.dims or buf.stride != self.stride or buf.uv_offset != self.uv_offset:
          raise ValueError('Unexpected NV12 camera layout')
        data = np.frombuffer(buf.data, np.uint8, count=self.size)
        np.frombuffer(self.shared, np.uint8, self.size, self.frame_offset + i * self.size)[:] = data
      self.connection.send((transforms, inputs))
      try:
        if started is None:
          result = self.receive(INFERENCE_TIMEOUT)
        else:
          deadline = started + .035
          result = self.receive(max(0., deadline - time.monotonic()))
          if time.monotonic() > deadline:
            raise TimeoutError('Springbok frame exceeded 35 ms')
      except TimeoutError:
        if not self.startup_grace_available:
          raise
        self.startup_grace_available = False
        self.drain_deadline = time.monotonic() + STARTUP_DRAIN_TIMEOUT
        log_event('sunny_startup_frame_late', model=self.key)
        return None
      if not prepare_only:
        self.startup_grace_available = False
      return None if prepare_only else result
    except BaseException:
      self.close()
      raise

  def close(self):
    if self.sender is not None:
      self.sender.close()
      self.sender = None
    if getattr(self, 'image_file', None) is not None:
      self.image_file.close()
      self.image_file = None
    self.image_owner = None
    if self.process is not None:
      self.process.kill()
      # The worker holds its process-wide GPU lock until actual exit. Reap
      # off the publication thread even when a USB syscall is stuck.
      threading.Thread(target=self.process.wait, name='sunny-reap', daemon=True).start()
      self.process = None
    if self.connection is not None:
      self.connection.close()
      self.connection = None
    if self.shared is not None:
      self.shared.close()
      self.shared = None
