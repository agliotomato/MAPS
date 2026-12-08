import fitz  # PyMuPDF

pdf_path = "poster.pdf"
doc = fitz.open(pdf_path)
page = doc.load_page(0)  # 첫 번째 페이지

# 300 DPI 설정
pix = page.get_pixmap(dpi=300)
pix.save("poster_high_res.png")