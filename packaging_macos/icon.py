"""Draw the app's rounded envelope and navigation arrow at build time."""
from PIL import Image, ImageDraw

im = Image.new("RGBA", (1024, 1024))
d = ImageDraw.Draw(im)
d.rounded_rectangle((80, 80, 944, 944), radius=198, fill="#132E42")
d.rounded_rectangle((214, 315, 810, 721), radius=62, fill="#F0FFFC")
d.line([(208, 342), (512, 555), (815, 342)], fill="#132E42", width=37, joint="curve")
d.polygon([(420, 554), (881, 186), (691, 647), (597, 519)], fill="#132E42")
d.polygon([(490, 522), (847, 222), (684, 584), (623, 473)], fill="#47D8B5")
im.save("MailPilot.icns", format="ICNS")
