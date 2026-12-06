"""Prepare FDA's Form 1932a so the browser can fill it in (site/report/fda-1932a.pdf).

Form FDA 1932a is how owners and veterinarians report an animal drug side effect,
lack of effect or product problem straight to FDA's Center for Veterinary Medicine.
FDA publishes it as an Adobe XFA form, which only Adobe Reader can fill. FDA's
accessible copy also carries ordinary PDF form fields, so this script:

  * downloads that copy (https://www.fda.gov/media/121602/download),
  * opens it (it is encrypted with an empty password, to set permissions),
  * removes the XFA layer, so every viewer shows the ordinary form fields,
  * saves it unencrypted, with the form's text and fields unchanged.

The report page fills the fields with pdf-lib, and reporters email the result to
CVM1932a@fda.hhs.gov as FDA asks (or our server sends it for them).

    pip install -e ".[forms]"      # pypdf and cryptography
    python3 scripts/build_fda_form.py            # downloads the form
    python3 scripts/build_fda_form.py form.pdf   # or use a copy you have
"""

import pathlib
import sys
import urllib.request

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

URL = "https://www.fda.gov/media/121602/download"
OUT = pathlib.Path(__file__).resolve().parent.parent / "site" / "report" / "fda-1932a.pdf"


def main() -> None:
    src = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if src is None:
        src = OUT.with_name("fda-1932a-source.pdf")
        with urllib.request.urlopen(URL, timeout=60) as r:
            src.write_bytes(r.read())
    r = PdfReader(src)
    if r.is_encrypted:
        r.decrypt("")
    w = PdfWriter(clone_from=r)
    af = w._root_object["/AcroForm"]
    if "/XFA" in af:
        del af[NameObject("/XFA")]
    w.set_need_appearances_writer(True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("wb") as f:
        w.write(f)
    if src.name == "fda-1932a-source.pdf":
        src.unlink()
    n = len(PdfReader(OUT).get_fields() or {})
    print(f"{OUT} ({OUT.stat().st_size // 1024} KB, {n} fields)")


if __name__ == "__main__":
    main()
