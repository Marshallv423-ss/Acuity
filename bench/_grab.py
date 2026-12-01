import sys
from PIL import ImageGrab
ImageGrab.grab().save(f"research/ingame/{sys.argv[1]}.png"); print("saved", sys.argv[1])
