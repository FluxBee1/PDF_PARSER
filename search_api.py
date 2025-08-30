# search_api.py
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from elasticsearch import Elasticsearch
import tempfile, shutil, os
import etl_pipeline  # import ETL functions

app = FastAPI()
es = Elasticsearch("http://localhost:9200")
INDEX_NAME = "pdf_index"

# Dummy auth token
API_TOKEN = "Fluxbee"

def verify_token(token: str):
    if token != API_TOKEN:
        raise HTTPException(status_code=403, detail="Invalid or missing token")

@app.post("/upload_pdf/")
async def upload_pdf(file: UploadFile = File(...), token: str = Depends(verify_token)):
    """Upload a PDF and trigger ETL indexing."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    etl_pipeline.index_pdf(tmp_path)
    os.remove(tmp_path)
    return {"message": f"{file.filename} indexed successfully"}

@app.get("/search/")
def search(query: str, token: str = Depends(verify_token)):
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
