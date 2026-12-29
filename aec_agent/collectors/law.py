"""Statute text from law.go.kr. Tables there are images, so they are saved too."""
import html
import re
from urllib.parse import quote

from . import COLLECTORS, Collector

BASE = "https://www.law.go.kr"


@COLLECTORS.register("law")
class LawGoKr(Collector):
    HOST = "law.go.kr"

    @staticmethod
    def locate(url, title, clause):
        """The site scrolls to an article given as /법령/NAME/제N조. It shows the edition now in force."""
        if not re.fullmatch(r"제\d+조(의\d+)?", clause):
            return url, False
        return f"{BASE}/{quote('법령')}/{quote(re.sub(r'\s', '', title).replace('·', 'ㆍ'))}/{quote(clause)}", True

    def fetch(self):
        s = self.spec
        page = f"{BASE}/LSW/lsInfoP.do?lsiSeq={s['lsi_seq']}"
        self.http.get(page, timeout=60).raise_for_status()
        r = self.http.get(f"{BASE}/LSW/lsInfoR.do", timeout=60, headers={"Referer": page},
                          params={"lsiSeq": s["lsi_seq"], "efYd": s["effective_date"].replace("-", ""),
                                  "chrClsCd": "010202", "ancYnChk": "0"})
        r.raise_for_status()
        r.encoding = "utf-8"
        if "제1조" not in r.text:
            raise RuntimeError("no article text in the response")
        body, recs, n = re.sub(r"(?s)<(script|style).*?</\1>", "", r.text), [], 0

        def table_image(m):
            nonlocal n
            found = re.search(r'src="([^"]+)"', m.group(0))
            src = html.unescape(found.group(1)) if found else ""
            if "flDownload" not in src:
                return ""
            n += 1
            img = self.http.get(src if src.startswith("http") else BASE + src, timeout=60)
            img.raise_for_status()
            recs.append(self.save(f"table_{n:02d}.gif", img.content, src))
            return f"\n[[table_{n:02d}]]\n"

        body = re.sub(r"<img[^>]*>", table_image, body)
        body = re.sub(r"</(p|div|li|tr|h\d)>|<br\s*/?>", "\n", body)
        text = html.unescape(re.sub(r"<[^>]+>", "", body))
        text = re.sub(r"[ \t\r\xa0]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n", text).strip()
        recs.append(self.save(f"{s['title']}.txt", text.encode("utf-8"), page,
                              published=s["effective_date"]))
        return recs
