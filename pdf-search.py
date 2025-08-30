from fastapi import FastAPI, UploadFile, File
from elasticsearch import Elasticsearch
import pdfplumber
import fitz  # PyMuPDF
import os
import shutil
import tempfile

app = FastAPI()

# Connect to Elasticsearch
es = Elasticsearch("http://localhost:9200")
INDEX_NAME = "pdf_index"

# Create index if not exists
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
            # Extract text paragraphs
            text = page.extract_text()
            if text:
                data.append({
                    "filename": filename,
                    "page_number": i + 1,
                    "content": text,
                    "type": "paragraph"
                })

            # Extract tables
            tables = page.extract_tables()
            for table in tables:
                table_text = "\n".join([", ".join(row) for row in table if row])
                data.append({
                    "filename": filename,
                    "page_number": i + 1,
                    "content": table_text,
                    "type": "table"
                })
    return data

def extract_images(pdf_path, filename):
    """Extract images (store caption/metadata)."""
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

@app.post("/upload_pdf/")
async def upload_pdf(file: UploadFile = File(...)):
    """Upload a PDF and index its content into Elasticsearch."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    filename = os.path.basename(file.filename)

    # Extract text, tables, and images
    extracted_data = []
    extracted_data.extend(extract_text_and_tables(tmp_path, filename))
    extracted_data.extend(extract_images(tmp_path, filename))

    # Index into Elasticsearch
    for record in extracted_data:
        es.index(index=INDEX_NAME, document=record)

    os.remove(tmp_path)
    return {"message": f"Successfully indexed {len(extracted_data)} items from {filename}"}

@app.get("/search/")
def search(query: str):
    """Search indexed PDFs."""
    res = es.search(index=INDEX_NAME, body={
        "query": {"match": {"content": query}}
    })

    results = [
        {
            "filename": hit["_source"]["filename"],
            "page_number": hit["_source"]["page_number"],
            "type": hit["_source"]["type"],
            "content": hit["_source"]["content"]
        }
        for hit in res["hits"]["hits"]
    ]
    return {"query": query, "results": results}
