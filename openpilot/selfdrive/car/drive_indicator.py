"""One press of the web indicator button while driving: seven flashes, or as long as the lane change needs.

Only decides how long the lamp is asked for. The lane change itself belongs to the driving software, which sees the lamp
like one of the lever.
"""
FLASHES = 7
LONGEST = 30.   # s, whatever happens
NO_LAMP = 3.    # s until the first flash has to be seen
CHANGING = ('laneChangeStarting', 'laneChangeFinishing')


class DriveIndicator:
  def __init__(self, stamp, side, now):
    self.stamp, self.side, self.started = stamp, side, now
    self.request = f'web:{stamp}'
    self.flashes = 0
    self.lit = self.changing = False

  def update(self, now, lamp, lane=None):
    """lamp: 'dark', the lit side or anything else. lane: (state, direction) of a fresh driving model. Returns why it ends."""
    if lamp not in ('dark', self.side):
      return 'driver_override' if lamp in ('left', 'right', 'both') else 'lamp_feedback_missing'
    if self.lit and lamp == 'dark':
      self.flashes += 1
    self.lit = lamp == self.side
    if lane is not None:
      state, direction = lane
      if state == CHANGING[0] and direction == self.side:
        self.changing = True
      elif self.changing:
        return 'lane_change_done'  # over the line, given up or taken over by the driver
    if now - self.started >= LONGEST:
      return 'time_over'
    if not self.flashes and not self.lit and now - self.started >= NO_LAMP:
      return 'lamp_feedback_missing'
    if self.flashes >= FLASHES and not self.changing:
      return 'flashes_done'
    return None

  @property
  def report(self):
    return {'stamp': self.stamp, 'side': self.side, 'flashes': self.flashes, 'changing': self.changing}
