"""麥克納姆輪混控。

座標定義（數值範圍 -1 ~ 1）：
  vx    前進(+) / 後退(-)
  vy    左移(+) / 右移(-)
  omega 左轉(+) / 右轉(-)  （逆時針為正）

如果實車方向相反，請調整 WHEEL_SIGNS 對應的輪子正負號。
"""
import os
import time

WHEEL_SIGNS = (1, 1, 1, 1)  # 左前, 右前, 左後, 右後


class MecanumDrive:
    def __init__(self, backend):
        self.backend = backend

    def drive(self, vx, vy, omega):
        # 實車輪子排列與標準 X 型相反，前後與左右的混控要對調
        wheels = [
            vy - vx + omega,  # 左前
            vy + vx - omega,  # 右前
            vy + vx + omega,  # 左後
            vy - vx - omega,  # 右後
        ]
        peak = max(1.0, max(abs(w) for w in wheels))
        self.backend.set_wheels([s * w / peak for s, w in zip(WHEEL_SIGNS, wheels)])


class PrintBackend:
    """電腦上測試用，只印出輪速，不會動馬達。"""

    def __init__(self):
        self.last = None

    def set_wheels(self, speeds):
        rounded = [round(s, 2) for s in speeds]
        if rounded != self.last:
            self.last = rounded
            print("wheels (FL, FR, RL, RR):", rounded)


class PCA9685:
    """PCA9685 PWM 晶片（I2C），只實作本專案需要的部分。"""

    def __init__(self, bus_no=1, addr=0x40, freq=1000):
        from smbus2 import SMBus
        self.bus = SMBus(bus_no)
        self.addr = addr
        prescale = round(25_000_000 / (4096 * freq)) - 1
        old = self.bus.read_byte_data(addr, 0x00)
        self.bus.write_byte_data(addr, 0x00, (old & 0x7F) | 0x10)  # 睡眠，才能設定頻率
        self.bus.write_byte_data(addr, 0xFE, prescale)
        self.bus.write_byte_data(addr, 0x00, old & ~0x10)  # 喚醒
        time.sleep(0.005)
        self.bus.write_byte_data(addr, 0x00, (old & ~0x10) | 0x80 | 0x20)

    def set_duty(self, ch, duty):
        base = 0x06 + 4 * ch
        if duty >= 1.0:
            regs = [0, 0x10, 0, 0]  # 全開
        elif duty <= 0.0:
            regs = [0, 0, 0, 0x10]  # 全關
        else:
            off = int(duty * 4095)
            regs = [0, 0, off & 0xFF, off >> 8]
        self.bus.write_i2c_block_data(self.addr, base, regs)


class GpioBackend:
    """依照馬達對照表控制四顆輪子。

    每顆輪: (PWM 通道, 方向腳1, 方向腳2)
    方向腳 ("pca", 通道) 由 PCA9685 輸出；("gpio", 腳位) 由樹莓派 GPIO（BCM）直接輸出。
    輸出 IN1 高、IN2 低為正轉，反過來為反轉（正反若與實車相反，改 WHEEL_SIGNS）。
    """

    GPIO_PINS = (25, 24)  # 右後輪方向腳

    def __init__(self):
        from gpiozero import LED
        self.pca = PCA9685(bus_no=1, addr=0x40)
        self.leds = {pin: LED(pin) for pin in self.GPIO_PINS}
        self.motors = [
            (0, ("pca", 2), ("pca", 1)),    # 左前
            (5, ("pca", 3), ("pca", 4)),    # 右前
            (6, ("pca", 8), ("pca", 7)),    # 左後
            (11, ("gpio", 25), ("gpio", 24)),  # 右後
        ]

    def _out(self, pin, high):
        kind, num = pin
        if kind == "pca":
            self.pca.set_duty(num, 1.0 if high else 0.0)
        elif high:
            self.leds[num].on()
        else:
            self.leds[num].off()

    def set_wheels(self, speeds):
        for (pwm_ch, in1, in2), s in zip(self.motors, speeds):
            if abs(s) < 1e-3:
                self._out(in1, False)
                self._out(in2, False)
                self.pca.set_duty(pwm_ch, 0.0)
                continue
            forward = s > 0
            self._out(in1, forward)
            self._out(in2, not forward)
            self.pca.set_duty(pwm_ch, min(1.0, abs(s)))


def make_backend():
    kind = os.environ.get("DRIVE_BACKEND", "print").lower()
    if kind == "gpio":
        return GpioBackend()
    return PrintBackend()
