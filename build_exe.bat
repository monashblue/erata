@echo off
REM Membangun dist\Erata\Erata.exe. Jalankan di Windows dengan Python 3.11+.
python -m venv .venv-build || goto :err
call .venv-build\Scripts\activate.bat
python -m pip install -r requirements.txt pyinstaller || goto :err
pyinstaller --noconfirm --clean erata.spec || goto :err
echo.
echo Selesai: dist\Erata\Erata.exe
exit /b 0
:err
echo Build gagal.
exit /b 1
