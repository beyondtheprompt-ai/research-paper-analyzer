import os,pathlib,sys
import fitz
repo=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(repo))
sys.path.insert(0,str(repo/"tests"))
from test_reading_brief import source_pages,provider
import nlp.brief as engine
from app import app
os.environ.update(RPA_WORKBENCH_AI="1",RPA_MODEL_PROVIDER="groq",RPA_GROQ_API_KEY="TEST_ONLY",RPA_GROQ_MODEL="FIXTURE_MODE_NO_INFERENCE")
with fitz.open() as pdf:
 for text in source_pages():
  page=pdf.new_page()
  assert page.insert_textbox(fitz.Rect(44,48,550,700),text,fontsize=11)>0
 pdf.save(os.environ.get("FIELDNOTES_QA_PDF", str(pathlib.Path(__file__).with_name("brief-fixture.pdf"))))
engine.complete,_=provider()
app.run(host="127.0.0.1",port=5218,debug=False,threaded=True)
