"""KCSC open API (kcsc.re.kr). Needs a key issued to the user: KCSC_API_KEY."""
import json
import os

from . import COLLECTORS, Collector


@COLLECTORS.register("kcsc")
class KcscApi(Collector):
    URL = "https://kcsc.re.kr/OpenApi/CodeViewer/{kind}/{code}"

    def fetch(self):
        key = os.environ.get("KCSC_API_KEY")
        if not key:
            raise PermissionError("KCSC_API_KEY is not set")
        recs = []
        for item in self.spec["codes"]:          # e.g. "KDS 442005"
            kind, code = item.split()
            url = self.URL.format(kind=kind, code=code)
            r = self.http.get(url, params={"key": key}, timeout=60)
            r.raise_for_status()
            data = json.dumps(r.json(), ensure_ascii=False).encode("utf-8")
            recs.append(self.save(f"{kind}_{code}.json", data, url))
        return recs
