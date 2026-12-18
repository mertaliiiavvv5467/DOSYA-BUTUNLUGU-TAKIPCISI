@echo off
REM Dosya Butunlugu Takipcisi - izleyiciyi ve kontrol panelini birlikte baslatir
cd /d "%~dp0"
start "FIM - Izleyici" cmd /k python monitor.py
timeout /t 2 /nobreak >nul
start "FIM - Kontrol Paneli" cmd /k python -m streamlit run dashboard.py
