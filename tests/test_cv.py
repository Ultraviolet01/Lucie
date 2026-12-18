import io
import json
import unittest
import zipfile

from docx import Document

from luice.cv import CVError, read_cv

LONG = "Ada Obi. Computer science graduate, University of Ilorin. Skills: Python, SQL, Excel. Intern at Acme in 2024."


def make_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)


def make_docx(*lines: str) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class ReadCVTest(unittest.TestCase):
    def test_pdf(self):
        self.assertIn("Computer science graduate", read_cv("cv.pdf", make_pdf(LONG)))

    def test_docx(self):
        self.assertIn("Skills: Python", read_cv("cv.docx", make_docx(LONG, "More lines here about projects")))

    def test_text_file(self):
        self.assertIn("Python", read_cv("cv.txt", LONG.encode()))

    def test_type_is_judged_by_content_not_name(self):
        self.assertIn("Python", read_cv("whatever.bin", make_pdf(LONG)))
        with self.assertRaises(CVError):
            read_cv("cv.pdf", b"not a pdf at all, just words " * 5)

    def test_refusals(self):
        for name, data in (("a.pdf", b""), ("a.pdf", b"%PDF" + b"x" * (11 * 1024 * 1024)),
                           ("a.pdf", b"%PDF-1.4 broken"), ("a.docx", b"PK\x03\x04junk"), ("a.png", b"\x89PNG....")):
            with self.assertRaises(CVError, msg=name):
                read_cv(name, data)

    def test_too_little_text(self):
        with self.assertRaises(CVError):
            read_cv("cv.pdf", make_pdf("Hi"))

    def test_unpacked_size_limit(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", b"0" * (41 * 1024 * 1024))
        with self.assertRaises(CVError):
            read_cv("bomb.docx", buf.getvalue())

    def test_long_text_is_cut(self):
        self.assertLessEqual(len(read_cv("a.txt", ("word " * 6000).encode())), 12000)

    def test_size_check_really_runs(self):
        import luice.cv as cv
        good = make_docx(LONG, "Second line about projects and tools")
        self.assertIn("Python", read_cv("a.docx", good))
        old, cv.MAX_UNPACKED = cv.MAX_UNPACKED, 1000
        try:
            with self.assertRaises(CVError):
                read_cv("a.docx", good)
        finally:
            cv.MAX_UNPACKED = old
