import cv2
import numpy as np
# 실제 jetbot_intrinsics.npz의 fisheye 보정값 (300 x 300).
K = np.array([[143.2957508614456, 0.0, 138.67498038726967], [0.0, 189.58453936376125, 148.47611271359023], [0.0, 0.0, 1.0]], dtype=np.float64)
D = np.array([[-0.05408291375859741], [0.017447572455028485], [0.010064162511082757], [-0.011088331860859293]], dtype=np.float64)
new_K = np.array([[122.7880315177573, 0.0, 113.92322806674656], [0.0, 162.45221686430526, 147.91255498298685], [0.0, 0.0, 1.0]], dtype=np.float64)
calibration_size = (300, 300)
map_x, map_y = cv2.fisheye.initUndistortRectifyMap(
    K, D, np.eye(3), new_K, calibration_size, cv2.CV_32FC1
)

# 원래 jetbot_ground_map.npz의 H. 현재 표시/모터 코드에서는 호출하지 않음.
GROUND_H = np.array([[-0.06466851925367215, 1.5246327907899957, -174.43866613735605], [0.38050813815005985, 0.4874950377133789, -38.537117903930195], [-0.001548233425962688, 0.031778483525208456, 1.0]], dtype=np.float64)

def corrected_pixel_to_ground(u, v):
    return cv2.perspectiveTransform(
        np.array([[[u, v]]], dtype=np.float64), GROUND_H
    )[0, 0]

def undistort_frame(frame):
    if frame.shape[1::-1] != calibration_size:
        raise ValueError("Frame size differs from 300x300 calibration")
    return cv2.remap(frame, map_x, map_y, cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT)

