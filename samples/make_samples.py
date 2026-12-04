"""Builds the voice, PDF and photo samples (the text samples are committed). Needs: pip install gtts reportlab pillow"""
import random
from pathlib import Path
here = Path(__file__).parent
from gtts import gTTS
gTTS("Bhaiya, Sharma Kirana se bol raha hoon. Parle G ke das carton aur Tata namak ke paanch carton bhej dena kal tak.", lang="hi").save(str(here / "case3_voice_hindi.mp3"))
from reportlab.pdfgen import canvas
c = canvas.Canvas(str(here / "case4_purchase_order.pdf")); y = 800
for l in ["PURCHASE ORDER  PO-2291", "Customer: Mehta Mart", "Date: 04-Dec-2026", "", "Item                               Qty (cartons)",
          "Bisleri 1 ltr water                  24", "Britania Gud Day cookies             8", "Surf Excel 1kg                       4",
          "Blue Premium Detergent Powder 2kg    6", "", "Deliver Monday. Payment on usual terms."]:
    c.drawString(60, y, l); y -= 24
c.save()
from PIL import Image, ImageDraw, ImageFont
random.seed(7)
im = Image.new("RGB", (900, 520), (236, 230, 210)); d = ImageDraw.Draw(im)
try: f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf", 36)
except OSError: f = ImageFont.load_default()
for i, l in enumerate(["Rao Supermart", "atta 10kg - 60 bag", "chini 5 kg - 50 bag", "Fortune tel 1L - 30 carton", "jaldi bhejna"]):
    d.text((50 + random.randint(-4, 4), 40 + i * 80 + random.randint(-4, 4)), l, fill=(25, 25, 90), font=f)
im.rotate(1.5, fillcolor=(236, 230, 210)).save(here / "case5_photo_list.jpg")
