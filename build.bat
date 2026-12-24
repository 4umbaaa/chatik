@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller || goto :fail
python -m PyInstaller --noconfirm --onefile --noconsole --icon chatik.ico --add-data "chatik.ico;." --add-data "fonts;fonts" --collect-all curl_cffi --distpath . --name chatik main.py || goto :fail
echo Done: chatik.exe
pause
exit /b
:fail
echo Build failed
pause
