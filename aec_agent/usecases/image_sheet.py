"""Photographed sheets: the values are only in the picture, the verdict is already keyed."""
from __future__ import annotations

import os
import random
import re

from ..config import read_jsonl
from . import BUILDERS, ItemBuilder, key_path

FONT = "C:/Windows/Fonts/malgun.ttf" if os.name == "nt" else "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"
ASK = "사진에 적힌 {what}이 기준에 맞는지 적합, 조건부 적합, 부적합, 판단 불가 중 하나로 답하고 근거를 설명해 줘."


def render(title: str, rows: list[tuple[str, str]], rng: random.Random, font_path: str):
    """A two-column form as a phone photo: tilt, uneven light, blur and sensor noise."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    big, font = ImageFont.truetype(font_path, 34), ImageFont.truetype(font_path, 26)
    wrap = [(k, [v[i:i + 24] for i in range(0, len(v), 24)] or [""]) for k, v in rows]
    h = 170 + sum(30 + 34 * len(v) for _, v in wrap)
    im = Image.new("RGB", (900, h + 50), "white")
    d = ImageDraw.Draw(im)
    d.text((450, 60), title, font=big, fill=(20, 20, 20), anchor="mm")
    y = 120
    for k, lines in wrap:
        hh = 30 + 34 * len(lines)
        d.rectangle((50, y, 330, y + hh), outline=(60, 60, 60), width=2, fill=(238, 238, 234))
        d.rectangle((330, y, 850, y + hh), outline=(60, 60, 60), width=2)
        d.text((66, y + hh / 2), k, font=font, fill=(20, 20, 20), anchor="lm")
        for i, ln in enumerate(lines):
            d.text((348, y + 32 + 34 * i), ln, font=font, fill=(20, 20, 60), anchor="lm")
        y += hh
    im = im.rotate(rng.uniform(-4, 4), expand=True, fillcolor=(96, 88, 80), resample=Image.BICUBIC)
    a = np.asarray(im, np.float32)
    light = np.linspace(rng.uniform(.72, .9), 1.0, a.shape[1])[None, :, None] * np.linspace(1.0, rng.uniform(.8, .95), a.shape[0])[:, None, None]
    noise = np.random.default_rng(rng.randrange(2 ** 32)).normal(0, 6, a.shape)
    return Image.fromarray(np.clip(a * light + noise, 0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(rng.uniform(.4, .9)))


@BUILDERS.register("image_sheet")
class ImageSheetItems(ItemBuilder):
    """Turns the text items of another use case into photographed forms."""

    def build(self):
        rng = random.Random(self.cfg.at("benchmark.seed"))
        src = read_jsonl(key_path(self.cfg, self.p["source"]))
        rng.shuffle(src)
        folder = self.cfg.path("answer_keys") / "images"
        folder.mkdir(parents=True, exist_ok=True)
        out = []
        for it in src[:self.p.get("max_items")]:
            title, rows, what = self._sheet(it)
            row = self.item(ASK.format(what=what), it["gold"], it["evidence"], it["doc"], it["code"],
                            source_id=it["id"], sheet=rows, **{k: it["meta"][k] for k in ("clause",) if k in it["meta"]})
            row["id"] = f"{self.spec['id']}-{it['id'].rsplit('-', 1)[-1]}"     # the question text repeats
            row["image"] = f"images/{row['id']}.jpg"
            render(title, rows, rng, self.p.get("font", FONT)).save(folder / f"{row['id']}.jpg", quality=82)
            out.append(row)
        return out

    @staticmethod
    def _sheet(it):
        m = it["meta"]
        if "item" in m:
            rows = [("적용 기준", it["doc"]), ("시험·확인 항목", m["item"])]
            rows += [("적용 조건", m["condition"])] if m["condition"] else []
            return "품질 확인 성과표", [*rows, ("측정값", f"{m['value']:g} {m['unit']}")], "측정값"
        q = it["question"].split("로 설계했다")[0]
        head, _, tail = q.rpartition("조건에서 ")
        name, value = re.fullmatch(r"(.+?) (-?[\d.]+\S*)", tail).groups()
        rows = [tuple(p.rsplit(" ", 1)) if " 해당" not in p else (p.split(" 해당")[0], "해당" + p.split(" 해당")[1])
                for p in head.strip().split(", ") if p]
        return "도로 설계 조건표", [*rows, (name, value)], name
