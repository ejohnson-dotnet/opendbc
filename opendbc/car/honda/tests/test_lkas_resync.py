import unittest
from types import SimpleNamespace as NS

from opendbc.can import CANPacker
from opendbc.car.honda.carcontroller import CarController
from opendbc.car.honda.hondacan import CanBus
from opendbc.car.honda.values import CruiseButtons, CruiseSettings, HondaFlags

SCM_BUTTONS = 0x296


def cruise_setting(msg):
  return (msg[1][0] >> 2) & 0x3


class TestStockLkasResync(unittest.TestCase):
  def setUp(self):
    self.cc = CarController.__new__(CarController)  # the resync only needs the state below
    self.cc.CP = NS(openpilotLongitudinalControl=False, flags=HondaFlags.BOSCH | HondaFlags.BOSCH_CANFD, safetyConfigs=[None])
    self.cc.packer = CANPacker("honda_common_canfd_generated")
    self.cc.CAN = CanBus(self.cc.CP)
    self.cc.frame = 1000
    self.cc.lkas_button_send_remaining = 0
    self.cc.last_lkas_button_frame = 0
    self.cc.lkas_mismatch_frames = 0
    self.cc.lkas_resync_attempts = 0

    self.CC = NS(enabled=True, cruiseControl=NS(cancel=False, resume=False))
    self.CC_SP = NS(mads=NS(available=True, enabled=True))
    self.CS = NS(lkas_hud={"LKAS_READY": 0}, cruise_buttons=0, cruise_setting=0, scm_ambient_light=0x5A)

  def run_frames(self, n):
    msgs = []
    for _ in range(n):
      msgs += self.cc.update_stock_lkas_resync(self.CC, self.CC_SP, self.CS)
      self.cc.frame += 1
    return msgs

  def presses(self, msgs):
    return sum(cruise_setting(m) == CruiseSettings.LKAS for m in msgs)

  def test_turns_stock_lkas_on_once(self):
    self.assertEqual([], self.run_frames(90))  # mismatch must be steady
    msgs = self.run_frames(30)
    self.assertEqual(3, self.presses(msgs))
    self.assertTrue(all(m[0] == SCM_BUTTONS and m[2] == self.cc.CAN.camera for m in msgs))

    self.CS.lkas_hud["LKAS_READY"] = 1
    msgs = self.run_frames(2000)
    self.assertEqual(0, self.presses(msgs))
    self.assertEqual(500, len(msgs))  # no gap in SCM_BUTTONS

  def test_relays_driver_buttons_after_press(self):
    self.run_frames(120)
    self.CS.lkas_hud["LKAS_READY"] = 1
    self.CS.cruise_buttons, self.CS.cruise_setting = CruiseButtons.RES_ACCEL, CruiseSettings.DISTANCE
    for m in self.run_frames(8):
      self.assertEqual(CruiseButtons.RES_ACCEL, m[1][0] >> 5)
      self.assertEqual(CruiseSettings.DISTANCE, cruise_setting(m))

  def test_attempts_limited(self):
    self.assertEqual(9, self.presses(self.run_frames(6000)))
    self.CC.enabled = False
    self.assertEqual([], self.run_frames(10))
    self.CC.enabled = True
    self.assertEqual(3, self.presses(self.run_frames(200)))

  def test_no_press(self):
    def case(name, change):
      with self.subTest(name):
        self.setUp()
        change()
        self.assertEqual([], self.run_frames(1000))

    case("in sync", lambda: self.CS.lkas_hud.update(LKAS_READY=1))
    case("mads off", lambda: setattr(self.CC_SP.mads, "enabled", False))
    case("acc not engaged", lambda: setattr(self.CC, "enabled", False))
    case("openpilot longitudinal", lambda: setattr(self.cc.CP, "openpilotLongitudinalControl", True))
    case("not CAN FD", lambda: setattr(self.cc.CP, "flags", HondaFlags.BOSCH | HondaFlags.BOSCH_RADARLESS))


if __name__ == "__main__":
  unittest.main()
