@echo off
rem Phone must be in OrangeFox, USB connected. Internal storage is only read.
where adb >nul 2>nul || (echo adb was not found. Run this from a window where adb works. & pause & exit /b 1)
echo Waiting for the phone (OrangeFox)...
adb wait-for-recovery
adb push "%~dp0copy-ios-to-sd.sh" /tmp/copy-ios-to-sd.sh || (pause & exit /b 1)
adb shell sh /tmp/copy-ios-to-sd.sh
pause
