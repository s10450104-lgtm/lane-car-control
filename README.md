# 車道辨識自走車控制介面

在樹梅派上執行一個網頁伺服器：
- 網頁即時顯示攝影機畫面，並疊上車道辨識結果（綠點為車道線、紅線為車道中心、藍線為車身中心）
- 可用按鈕或鍵盤 W/A/S/D/Q/E 手動操控麥克納姆輪
- 自動模式會依車道偏移量前進與轉向

## 檔案結構

```
lane_car/
├─ app.py              Flask 伺服器、控制迴圈、API
├─ lane_detect.py      車道辨識（OpenCV）
├─ camera.py           攝影機（樹梅派 CSI 攝影機 / USB 攝影機）
├─ motor.py            麥克納姆輪混控與馬達輸出（需依驅動板實作）
├─ templates/index.html  操控網頁
└─ requirements.txt
```

## 在樹梅派上安裝

建議使用 Raspberry Pi OS（Bookworm），用系統套件安裝：

```bash
sudo apt update
sudo apt install -y python3-flask python3-opencv python3-numpy python3-picamera2
```

把 `lane_car` 資料夾複製到樹梅派，然後執行：

```bash
cd lane_car
python3 app.py
```

在同一個區網的手機或電腦瀏覽器開啟 `http://<樹梅派IP>:5000`。
（樹梅派 IP 可用 `hostname -I` 查詢。）

## 在電腦上測試（不需要樹梅派）

```bash
pip install -r requirements.txt
python app.py
```

電腦會用 USB 攝影機（或 `camera.py` 的 index 所指定的鏡頭），馬達輸出預設為 `PrintBackend`，只會在終端機印出輪速，不會動馬達。

## 馬達驅動（實車）

`motor.py` 的 `GpioBackend` 已依照馬達對照表實作：

| 馬達 | PWM（PCA9685 通道） | 方向腳位 |
|---|---|---|
| 左前輪 | 0 | 通道 2 / 1 |
| 右前輪 | 5 | 通道 3 / 4 |
| 左後輪 | 6 | 通道 8 / 7 |
| 右後輪 | 11 | 樹莓派 GPIO 25 / 24 |

使用前請先在樹莓派上：

```bash
sudo raspi-config        # Interface Options → I2C → Enable
sudo apt install -y python3-smbus2 python3-gpiozero
sudo i2cdetect -y 1      # 應該會看到 0x40
```

執行實車模式：

```bash
DRIVE_BACKEND=gpio python3 app.py
```

若 `i2cdetect` 看不到 `0x40`，請檢查接線或 PCA9685 的位址設定，並修改 `motor.py` 的 `addr=0x40`。

## 第一次上車前的檢查

1. **輪子方向**：先把車架空，手動送 W（前進），確認四個輪子都是往前轉。若某個輪子方向相反，修改 `motor.py` 的 `WHEEL_SIGNS`。
2. **左右方向**：按 A（左轉）、D（右轉）、Q（左移）、E（右移），確認與按鍵相符。不符合就調整 `WHEEL_SIGNS` 或混控公式。
3. **車道辨識**：把車放在車道上，看網頁畫面的綠點是否落在車道線上。若不準，調整 `lane_detect.py` 的：
   - 白色門檻：`_mask` 裡 `white` 的 HSV 範圍
   - 黃色門檻：`yellow` 的 HSV 範圍
   - 感興趣區域：`self.roi` 與 `self.top`
4. **自動模式**：先在空曠場地低速測試，確認偏移方向正確（車道在右邊時應該往右修正）。

## 可調參數

| 位置 | 參數 | 說明 |
|---|---|---|
| `app.py` | `AUTO_SPEED` | 自動模式前進速度 |
| `app.py` | `STEER_GAIN` | 轉向增益，太大會左右搖擺，太小會偏離車道 |
| `app.py` | `WATCHDOG_S` | 網頁斷線後多久自動停車 |
| `app.py` | `FPS` | 控制與影像更新頻率 |

## 注意事項

- 本系統目前只用視覺做車道跟隨，沒有使用超音波避障。實車測試時請保持人員在旁邊，隨時按空白鍵或「停止」。
- 網頁按鍵若斷線超過 0.5 秒，車子會自動停止。
- 自動模式下手動按鍵會被忽略，按空白鍵會切回手動模式。
