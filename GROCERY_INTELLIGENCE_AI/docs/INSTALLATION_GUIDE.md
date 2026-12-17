# Windows PowerShell Installation & Troubleshooting Guide

## Prerequisites

- **Supported Python Version**: Python **3.11 – 3.14** (verified on **Python 3.14.3**, Windows 64-bit).
- **IDE**: Visual Studio Code (recommended) with the Microsoft Python extension.

## Step-by-Step Setup (Windows PowerShell)

### 1. Extract the ZIP Package
Extract `GROCERY_INTELLIGENCE_AI_ENTERPRISE.zip` so you have a single project folder `GROCERY_INTELLIGENCE_AI\`.

### 2. Open the Folder in VS Code
Open VS Code -> `File` -> `Open Folder...` -> select `GROCERY_INTELLIGENCE_AI`. Open a PowerShell terminal (`Ctrl + ~`).

### 3. Verify Python & Create a Virtual Environment
```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
*(If PowerShell blocks script activation, run: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and re-run `.\.venv\Scripts\Activate.ps1`.)*

### 4. Install Dependencies
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Configure Environment Variables (Optional)
```powershell
Copy-Item .env.example .env
```

### 6. Initialize & Seed the Database (Synthetic Sample Data)
```powershell
python scripts/generate_sample_data.py
```
This creates `data/processed/grocery_intelligence.db` with 8 normalized tables, 36 synthetic SKUs, 8 categories, 6 suppliers, and 365 days of synthetic daily sales, plus CSV copies in `data/sample/`.

### 7. Run the Automated Test Suite
```powershell
pytest tests -v
```

### 8. Launch the Application
```powershell
streamlit run app.py
```
Open your browser to `http://localhost:8501`.

### 9. Regenerate the PDF Project Report (Optional)
```powershell
python scripts/generate_pdf_report.py
```
Output is written to `reports/GROCERY_INTELLIGENCE_AI_Project_Report.pdf`.

---

## Troubleshooting Common Windows Errors

1. **"`python.exe` cannot be accessed by the system" (Windows Store App Execution Alias)**
   - Cause: Windows maps `python.exe` in `AppData\Local\Microsoft\WindowsApps` to the Microsoft Store stub.
   - Fix: Open **Windows Settings -> Apps -> Advanced app settings -> App execution aliases** and turn **OFF** `python.exe` and `python3.exe`, OR invoke the direct Python binary (e.g., `C:\Users\<USER>\AppData\Local\Python\pythoncore-3.14-64\python.exe -m venv .venv`).

2. **`Activate.ps1 cannot be loaded because running scripts is disabled`**
   - Fix: Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in the current PowerShell terminal before activating `.venv`.

3. **Matplotlib font-cache warning or slow first import**
   - Fix: Set `$env:MPLCONFIGDIR = "$PWD\reports\.mplcache"` before running scripts if your user AppData folder is restricted.

4. **Port 8501 already in use**
   - Fix: Launch Streamlit on another port: `streamlit run app.py --server.port 8502`.
