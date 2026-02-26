
## Activate Virtual Environment
### PowerShell
- .\.venv\Scripts\activate.ps1
### Bash
- source .venv/Scripts/activate

## Install Packages
- pip install -r requirements.txt

## Backend URI
- http://localhost:8000/docs

## Run Streamlit
- streamlit run src/frontend/app.py                                              

## Local Ingestiong
- Set LOCAL_INGEST_ENABLED=true in .env
- Drop a .csv file into ingest
- Trigger: curl -X POST http://localhost:8000/api/v1/ingest/local


fix terminal font size
Click gear in upper-right hand corner
Terminal
"terminal.integrated.fontSize": 18