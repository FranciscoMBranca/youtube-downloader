from PIL import Image, ImageDraw
S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
# fundo: quadrado arredondado com degradê vermelho
grad = Image.new("RGBA", (S, S))
gp = grad.load()
for y in range(S):
    for x in range(S):
        t = (x + y) / (2 * S)
        gp[x, y] = (int(244 - 60 * t), int(63 - 40 * t), int(94 - 50 * t), 255)
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle((40, 40, S - 40, S - 40), radius=230, fill=255)
img.paste(grad, (0, 0), mask)
d = ImageDraw.Draw(img)
W = (255, 255, 255, 255)
# seta de download
d.rounded_rectangle((452, 190, 572, 560), radius=40, fill=W)
d.polygon([(250, 520), (774, 520), (512, 790)], fill=W)
# base
d.rounded_rectangle((250, 810, 774, 880), radius=35, fill=W)
img.save("app.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
img.resize((512, 512), Image.LANCZOS).save("icon_preview.png")
