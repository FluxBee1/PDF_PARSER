# etl_pipeline.py
import pdfplumber
import fitz  # PyMuPDF
from elasticsearch import Elasticsearch
import os

es = Elasticsearch("http://localhost:9200")
INDEX_NAME = "pdf_index"

def create_index():
    """Create Elasticsearch index if not exists"""
    if not es.indices.exists(index=INDEX_NAME):
        es.indices.create(index=INDEX_NAME, body={
            "mappings": {
                "properties": {
                    "filename": {"type": "keyword"},
                    "page_number": {"type": "integer"},
                    "content": {"type": "text"},
                    "type": {"type": "keyword"}  # paragraph, table, image
                }
            }
        })

def extract_text_and_tables(pdf_path, filename):
    """Extract paragraphs and tables from PDF."""
    data = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            # Extract text
            text = page.extract_text()
            if text:
                data.append({
                    "filename": filename,
                    "page_number": i + 1,
                    "content": text.strip(),
                    "type": "paragraph"
                })

            # Extract tables
            tables = page.extract_tables()
            for table in tables:
                # Safely join table rows, replacing None with ""
                cleaned_rows = []
                for row in table:
                    if row:
                        cleaned_row = [str(cell).strip() if cell else "" for cell in row]
                        if any(cleaned_row):  # skip completely empty rows
                            cleaned_rows.append(", ".join(cleaned_row))

                if cleaned_rows:
                    table_text = "\n".join(cleaned_rows)
                    data.append({
                        "filename": filename,
                        "page_number": i + 1,
                        "content": table_text,
                        "type": "table"
                    })
    return data

def extract_images(pdf_path, filename):
    """Extract images metadata only."""
    data = []
    doc = fitz.open(pdf_path)
    for i, page in enumerate(doc):
        images = page.get_images(full=True)
        for img_index, img in enumerate(images, start=1):
            xref = img[0]
            base_image = doc.extract_image(xref)
            image_info = f"Image {img_index} on page {i+1}, size: {base_image['width']}x{base_image['height']}"
            data.append({
                "filename": filename,
                "page_number": i + 1,
                "content": image_info,
                "type": "image"
            })
    return data

def index_pdf(pdf_path):
    """Run ETL and index to Elasticsearch"""
    filename = os.path.basename(pdf_path)
    create_index()

    extracted_data = []
    extracted_data.extend(extract_text_and_tables(pdf_path, filename))
    extracted_data.extend(extract_images(pdf_path, filename))

    for record in extracted_data:
        es.index(index=INDEX_NAME, document=record)

    print(f"Indexed {len(extracted_data)} items from {filename}")

# Run manually
if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        print("Usage: python etl_pipeline.py <pdf_path>")
    else:
        index_pdf(sys.argv[1])
