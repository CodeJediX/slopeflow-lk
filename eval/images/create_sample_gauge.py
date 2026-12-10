import numpy as np

# Create a clean binary PPM image (P6 format) without needing PIL
width, height = 320, 240
header = f"P6\n{width} {height}\n255\n".encode("ascii")

# Background: water surface (blueish-gray) and staff gauge (white board with black cm marks)
img = np.full((height, width, 3), 40, dtype=np.uint8)

# Staff gauge board at center: x from 140 to 180
img[:, 140:180] = [240, 240, 240]

# Water level from bottom up to y = 140 (100 pixels height)
img[140:, :] = [20, 80, 140]

# Ruler marks every 10 pixels
for y in range(20, 220, 10):
    img[y, 140:160] = [0, 0, 0]

with open("/home/pamindu39/floodsentinel/eval/images/gauge_sample.ppm", "wb") as f:
    f.write(header)
    f.write(img.tobytes())

print("Generated sample gauge image in PPM format.")
