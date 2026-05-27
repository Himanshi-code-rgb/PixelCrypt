# Dummy cv2.py file
# This file mocks OpenCV (cv2) to bypass the large 40MB opencv-python installation.
# The 'stegano' library imports cv2 in its generators module, but the basic LSB steganography
# functions we use do not actually execute any cv2 functions.
