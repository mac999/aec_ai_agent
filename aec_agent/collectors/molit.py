"""Attachments of a MOLIT administrative-rule notice."""
import html
import re
from urllib.parse import unquote

from . import COLLECTORS, Collector

HOST = "https://www.molit.go.kr"


@COLLECTORS.register("molit")
class MolitNotice(Collector):
    def fetch(self):
        url = f"{HOST}/USR/I0204/m_45/dtl.jsp?idx={self.spec['idx']}"
        page = self.http.get(url, timeout=60)
        page.raise_for_status()
        page.encoding = "utf-8"
        date = re.search(r"등록일\s*(?:<[^>]+>\s*)*(\d{4}-\d\d-\d\d)", page.text)
        want, recs = re.compile(self.spec.get("include", ".")), []
        for href in dict.fromkeys(re.findall(r'href="(/LCMS/DWN[^"]+)"', page.text)):
            link = html.unescape(href)
            name = unquote(link.split("fileName=")[-1])
            if not want.search(name):
                continue
            r = self.http.get(HOST + link.replace("+", "%2B"), headers={"Referer": url}, timeout=600)
            r.raise_for_status()
            if r.content[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
                raise RuntimeError(f"{name}: got a web page instead of the file")
            recs.append(self.save(name, r.content, url, published=date and date.group(1)))
        return recs
