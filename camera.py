import cv2

WIDTH, HEIGHT = 320, 240


class Camera:
    def __init__(self, index=0, width=WIDTH, height=HEIGHT):
        try:
            from picamera2 import Picamera2
            self._pi = Picamera2()
            config = self._pi.create_video_configuration(
                main={"size": (width, height), "format": "RGB888"})
            self._pi.configure(config)
            self._pi.start()
            self._cap = None
        except ImportError:
            # 電腦測試或 USB 攝影機時使用
            self._pi = None
            self._cap = cv2.VideoCapture(index)
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def read(self):
        if self._pi is not None:
            # Picamera2 的 RGB888 陣列在記憶體中是 OpenCV 使用的 BGR 順序；車上攝影機是倒裝的，所以旋轉 180 度
            return cv2.rotate(self._pi.capture_array(), cv2.ROTATE_180)
        ok, frame = self._cap.read()
        return frame if ok else None
