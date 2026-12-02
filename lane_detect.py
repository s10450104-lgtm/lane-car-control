import cv2
import numpy as np


class LaneDetector:
    def __init__(self, width=320, height=240):
        self.w = width
        self.h = height
        self.top = int(height * 0.5)
        self.roi = np.array([[
            (0, height - 1),
            (width - 1, height - 1),
            (int(width * 0.75), self.top),
            (int(width * 0.25), self.top),
        ]], dtype=np.int32)
        self.half_width = width * 0.2
        self.offset = 0.0
        self.kernel = np.ones((3, 3), np.uint8)

    def _mask(self, frame):
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        white = cv2.inRange(hsv, (0, 0, 180), (180, 70, 255))
        yellow = cv2.inRange(hsv, (15, 80, 80), (35, 255, 255))
        mask = cv2.bitwise_or(white, yellow)
        roi = np.zeros_like(mask)
        cv2.fillPoly(roi, self.roi, 255)
        mask = cv2.bitwise_and(mask, roi)
        return cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)

    def process(self, frame):
        frame = cv2.resize(frame, (self.w, self.h))
        mask = self._mask(frame)
        mid = self.w // 2

        lefts, rights, centers, widths = [], [], [], []
        for y in np.linspace(self.h - 1, self.top, 10).astype(int):
            xs = np.flatnonzero(mask[max(0, y - 2):y + 1].any(axis=0))
            left_xs = xs[xs < mid]
            right_xs = xs[xs >= mid]
            l = int(left_xs.max()) if left_xs.size else None
            r = int(right_xs.min()) if right_xs.size else None
            if l is not None:
                lefts.append((l, int(y)))
            if r is not None:
                rights.append((r, int(y)))
            if l is not None and r is not None:
                centers.append((l + r) / 2)
                widths.append((r - l) / 2)

        found = True
        if centers:
            cx = float(np.median(centers))
            self.half_width = 0.8 * self.half_width + 0.2 * float(np.median(widths))
        elif lefts:
            cx = float(np.median([x for x, _ in lefts])) + self.half_width
        elif rights:
            cx = float(np.median([x for x, _ in rights])) - self.half_width
        else:
            found = False
            cx = None

        overlay = frame.copy()
        cv2.polylines(overlay, self.roi, True, (255, 255, 0), 1)
        for x, y in lefts + rights:
            cv2.circle(overlay, (x, y), 2, (0, 255, 0), -1)
        cv2.line(overlay, (mid, self.h - 1), (mid, self.top), (255, 0, 0), 1)

        if found:
            cxi = int(cx)
            cv2.line(overlay, (cxi, self.h - 1), (cxi, self.top), (0, 0, 255), 2)
            raw = max(-1.0, min(1.0, (cx - mid) / mid))
            self.offset = 0.6 * self.offset + 0.4 * raw
            cv2.putText(overlay, "offset %+.2f" % self.offset, (8, 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        else:
            cv2.putText(overlay, "LANE LOST", (8, 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)

        info = {"found": found, "offset": round(self.offset, 3) if found else None}
        return overlay, info
