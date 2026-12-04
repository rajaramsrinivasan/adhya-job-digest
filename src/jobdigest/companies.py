"""Match a job's company name against the recognised women-friendly list."""
import re
from pathlib import Path

import yaml

SUFFIXES = (
    r"\b(private|pvt|limited|ltd|llp|inc|incorporated|corp|corporation|co|company|"
    r"plc|india|technologies|services|solutions|group|global)\b"
)


def normalise(name: str) -> str:
    n = (name or "").lower().replace("&", " and ")
    n = re.sub(r"[^a-z0-9 ]+", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def core(name: str) -> str:
    """Name without legal/generic suffixes, e.g. 'Genpact India Pvt Ltd' -> 'genpact'."""
    n = re.sub(SUFFIXES, " ", normalise(name))
    return re.sub(r"\s+", " ", n).strip()


class CompanyList:
    def __init__(self, path: Path):
        raw = yaml.safe_load(path.read_text()) or {}
        self.entries = []  # (display_name, source, [aliases])
        for source, items in raw.items():
            for item in items or []:
                display, _, alias_str = str(item).partition("|")
                aliases = [display] + [a for a in alias_str.split(",") if a.strip()]
                keys = {core(a) or normalise(a) for a in aliases}
                self.entries.append((display.strip(), source, [k for k in keys if k]))

    def match(self, company: str):
        """Return (display_name, source) or None."""
        c_core, c_full = core(company), normalise(company)
        if not c_full:
            return None
        for display, source, keys in self.entries:
            for k in keys:
                if c_core == k or c_full == k:
                    return display, source
                # "genpact india" starts with "genpact"; short keys need a word boundary
                if c_core.startswith(k + " ") or c_full.startswith(k + " "):
                    return display, source
                if len(k) >= 7 and re.search(rf"\b{re.escape(k)}\b", c_full):
                    return display, source
        return None


class PriorityList(CompanyList):
    """data/priority_companies.yaml: 'Name | aliases @ cities' per line."""

    def __init__(self, path: Path):
        self.entries, self.cities = [], {}
        if not path.exists():
            return
        raw = yaml.safe_load(path.read_text()) or {}
        for source, items in raw.items():
            for item in items or []:
                text, _, city_str = str(item).partition("@")
                display, _, alias_str = text.partition("|")
                display = display.strip()
                aliases = [display] + [a for a in alias_str.split(",") if a.strip()]
                keys = {core(a) or normalise(a) for a in aliases}
                self.entries.append((display, source, [k for k in keys if k]))
                self.cities[display] = [c.strip() for c in city_str.split(",") if c.strip()]

    def searches(self) -> list[tuple[str, str]]:
        """(company, city) pairs to search."""
        return [(name, city) for name, cities in self.cities.items() for city in cities]
