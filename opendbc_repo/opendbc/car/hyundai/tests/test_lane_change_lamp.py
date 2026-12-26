from types import SimpleNamespace as NS

import pytest

from opendbc.can import CANPacker, CANParser
from opendbc.car.hyundai import hyundaicanfd as fd

SECOND = 1_000_000_000


def drive(speed=25., left=True, right=False, state=None, **out):
  meta = NS(laneChangeState=fd.LaneChangeState.off if state is None else state, laneChangeAvailableLeft=left, laneChangeAvailableRight=right)
  out = {**dict(vEgo=speed, canValid=True, canTimeout=False, gearShifter='drive', steerFaultTemporary=False, steerFaultPermanent=False), **out}
  return NS(out=NS(**out), modelV2=NS(timestampEof=0, meta=meta), trailer_connected=False)


def run(lamp, car, start, seconds, active=True, stale=False):
  result, now = 0, start
  while now <= start + seconds * SECOND:
    car.modelV2.timestampEof = now - (SECOND if stale else 50_000_000)
    result = lamp.update(car, NS(latActive=active), now)
    now += 50_000_000
  return result


def test_green_only_when_a_lane_change_is_possible():
  for car, options, expected in (
    (drive(), {}, 2), (drive(left=False, right=True), {}, 2), (drive(left=False), {}, 1), (drive(speed=8.), {}, 1),
    (drive(), {'stale': True}, 1), (drive(), {'active': False}, 0), (drive(canValid=False), {}, 0), (drive(gearShifter='reverse'), {}, 0),
    (drive(steerFaultTemporary=True), {}, 0), (drive(left=False, state=fd.LaneChangeState.laneChangeStarting), {}, 2)):
    assert run(fd.LaneChangeLamp(), car, SECOND, 3, **options) == expected
  trailer = drive()
  trailer.trailer_connected = True
  assert run(fd.LaneChangeLamp(), trailer, SECOND, 3) == 1


def test_short_changes_do_not_flicker_but_disengaging_is_immediate():
  lamp = fd.LaneChangeLamp()
  assert run(lamp, drive(), SECOND, .4) == 1
  assert run(lamp, drive(), 2 * SECOND, 1) == 2
  assert run(lamp, drive(left=False), 4 * SECOND, 1.2) == 2
  assert run(lamp, drive(left=False), 6 * SECOND, 2) == 1
  assert run(lamp, drive(), 9 * SECOND, 1) == 2
  assert run(lamp, drive(), 11 * SECOND, 0, active=False) == 0


@pytest.mark.parametrize('camera', [True, False])
@pytest.mark.parametrize('stock,message,assist,expected', [(0, 0, 2, 2), (0, 0, 1, 1), (0, 0, 0, 0), (1, 0, 2, 1), (2, 0, 1, 2), (4, 0, 2, 4), (5, 0, 2, 5), (0, 3, 2, 0)])
def test_the_states_of_the_ecu_have_priority(camera, stock, message, assist, expected):
  packer = CANPacker('hyundai_canfd_generated')
  source, shown = (CANParser('hyundai_canfd_generated', [('ADRV_0x1ea', 0)], bus) for bus in (2, 0))
  now = 10 * SECOND
  source.update([now, [packer.make_can_msg('ADRV_0x1ea', 2, {'SET_ME_FF': 255, 'HDA_MODE2': stock, 'AUTOLANECHANGE_MSG': message, 'LANELINE_CURVATURE': 3})]])
  frame, = fd._ev6_three_lane_message(packer, 0, source, now, None, camera=camera, assist=assist)
  shown.update([now, [frame]])
  assert shown.vl['ADRV_0x1ea']['HDA_MODE2'] == expected
  assert shown.vl['ADRV_0x1ea']['LANELINE_CURVATURE'] == 3 and shown.vl['ADRV_0x1ea']['SET_ME_FF'] == 255


class Messages(dict):
  def __init__(self, now, **nav):
    super().__init__(carrotMan=NS(**{**dict(activeCarrot=0, nRoadLimitSpeed=0), **nav}))
    self.valid = self.alive = {'carrotMan': True}
    self.logMonoTime = {'carrotMan': now}


def test_nav_is_ready_with_a_route_or_a_limit_and_green_while_it_holds_the_speed():
  from opendbc.car.hyundai.cluster_indicators import NavLamp
  now, on = 10 * SECOND, NS(enabled=True, longActive=True)
  assert NavLamp().update(Messages(now), on, now, False) == 0
  assert NavLamp().update(Messages(now, activeCarrot=2), on, now, False) == 1
  assert NavLamp().update(Messages(now, nRoadLimitSpeed=110), on, now, False) == 1
  assert NavLamp().update(Messages(now - 3 * SECOND, nRoadLimitSpeed=110), on, now, False) == 0
  lamp, sm = NavLamp(), Messages(now, nRoadLimitSpeed=110)
  assert lamp.update(sm, on, now, True) == 2
  assert lamp.update(sm, on, now + SECOND, False) == 2 and lamp.update(sm, on, now + 2 * SECOND - 1, False) == 1
  assert lamp.update(sm, NS(enabled=True, longActive=False), now, True) == 0


@pytest.mark.parametrize('oper,onoff,mode,lamp,expected', [(0, 2, 1, 2, 2), (0, 1, 1, 1, 1), (0, 2, 0, 2, 0), (1, 2, 1, 2, 1), (3, 2, 1, 2, 3), (0, 2, 1, 0, 0), (0, 2, 2, 1, 1)])
@pytest.mark.parametrize('seen', [True, False])
def test_nav_only_fills_the_dark_lamp_of_the_ecu(oper, onoff, mode, lamp, expected, seen):
  values = dict(ACCMode=mode)
  stock = dict(NSCCOper=oper, NSCCOnOff=onoff) if seen else {}
  fd._copy_ev6_scc_display(values, stock)
  silent = NS(ts_nanos={}, vl={})
  fd._show_ev6_nav(values, stock, silent, 10 * SECOND, lamp)
  assert values['NSCCOper'] == (expected if seen else lamp if mode else 0)
