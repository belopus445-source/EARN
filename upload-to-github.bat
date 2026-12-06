@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It copies the configured folder into a GitHub repository, creates one
rem commit, pushes it to the configured branch, and pauses before closing.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be uploaded.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Use owner/repository or a full HTTPS GitHub URL.
set "REPO_INPUT=owner/repository"
set "BRANCH=main"
set "COMMIT_MESSAGE=Upload files from configured folder"

rem Paste the token here. Required permissions: Contents read and write.
set "GITHUB_TOKEN=PASTE_YOUR_GITHUB_TOKEN_HERE"
rem =========================================================

rem The GUI is embedded as compressed Base64 as a first-run bootstrap.
rem After the first successful push, the BAT loads upload-gui.ps1 from the
rem cloned GitHub repository and keeps that copy as the source of truth.
set "POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "OLLIE_GUI_FILE=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.ps1"
set "OLLIE_GUI_GZ=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.gz"
set "OLLIE_GUI_FROM_REMOTE=0"
set "OLLIE_GUI_STARTED=0"
set "OLLIE_GUI_B64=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"

set "WORK_DIR="
set "ASKPASS_FILE="

if not defined GITHUB_TOKEN (
    >&2 echo ERROR: GITHUB_TOKEN is empty in the configuration block.
    set "RESULT=2"
    goto :cleanup
)

if /I "%GITHUB_TOKEN%"=="PASTE_YOUR_GITHUB_TOKEN_HERE" (
    >&2 echo ERROR: replace PASTE_YOUR_GITHUB_TOKEN_HERE with the real token.
    set "RESULT=2"
    goto :cleanup
)

if not exist "%SOURCE_DIR%\." (
    >&2 echo ERROR: source directory does not exist: "%SOURCE_DIR%"
    set "RESULT=2"
    goto :cleanup
)

where git >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: Git was not found in PATH.
    set "RESULT=2"
    goto :cleanup
)

where robocopy >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: Robocopy was not found in PATH.
    set "RESULT=2"
    goto :cleanup
)

if not exist "%POWERSHELL_EXE%" (
    >&2 echo ERROR: Windows PowerShell was not found.
    set "RESULT=2"
    goto :cleanup
)

rem Accept either owner/repository or an HTTPS GitHub URL.
set "REMOTE_URL=%REPO_INPUT%"
if /I not "%REMOTE_URL:~0,19%"=="https://github.com/" set "REMOTE_URL=https://github.com/%REPO_INPUT%"
if /I not "%REMOTE_URL:~-4%"==".git" set "REMOTE_URL=%REMOTE_URL%.git"

if /I not "%REMOTE_URL:~0,19%"=="https://github.com/" (
    >&2 echo ERROR: repository must be a GitHub HTTPS URL or owner/repository.
    set "RESULT=2"
    goto :cleanup
)

git check-ref-format --branch "%BRANCH%" >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: invalid branch name: "%BRANCH%"
    set "RESULT=2"
    goto :cleanup
)

set "WORK_DIR=%TEMP%\github-upload-%RANDOM%-%RANDOM%"
set "ASKPASS_FILE=%TEMP%\github-upload-askpass-%RANDOM%-%RANDOM%.cmd"
if exist "%WORK_DIR%" (
    >&2 echo ERROR: temporary work directory already exists: "%WORK_DIR%"
    set "RESULT=2"
    goto :cleanup
)

rem Git invokes this helper for HTTP credentials. The token stays in the
rem process environment and is not embedded in the remote URL.
> "%ASKPASS_FILE%" echo @echo off
>> "%ASKPASS_FILE%" echo setlocal DisableDelayedExpansion
>> "%ASKPASS_FILE%" echo echo(%%~1 ^| findstr /I "Username" ^>nul
>> "%ASKPASS_FILE%" echo if not errorlevel 1 ^(
>> "%ASKPASS_FILE%" echo   echo x-access-token
>> "%ASKPASS_FILE%" echo   exit /b 0
>> "%ASKPASS_FILE%" echo ^)
>> "%ASKPASS_FILE%" echo echo(%%GITHUB_TOKEN%%

if not exist "%ASKPASS_FILE%" (
    >&2 echo ERROR: could not create the temporary Git credential helper.
    set "RESULT=2"
    goto :cleanup
)

set "GIT_ASKPASS=%ASKPASS_FILE%"
set "GIT_TERMINAL_PROMPT=0"

>&2 echo Preparing the local copy...
git -c credential.helper= -c credential.username=x-access-token clone --branch "%BRANCH%" --single-branch -- "%REMOTE_URL%" "%WORK_DIR%" >nul 2>&1
if errorlevel 1 goto :clone_failed

>&2 echo Loading the GUI module...
if exist "%WORK_DIR%\upload-gui.ps1" (
    findstr /C:"GUI_BUILD=2" "%WORK_DIR%\upload-gui.ps1" >nul 2>&1
    if not errorlevel 1 set "OLLIE_GUI_FROM_REMOTE=1"
)

if "%OLLIE_GUI_FROM_REMOTE%"=="1" (
    copy /Y "%WORK_DIR%\upload-gui.ps1" "%OLLIE_GUI_FILE%" >nul
    if errorlevel 1 goto :gui_failed
) else (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$data = [Convert]::FromBase64String($env:OLLIE_GUI_B64); [IO.File]::WriteAllBytes($env:OLLIE_GUI_GZ, $data); $inStream = [IO.File]::OpenRead($env:OLLIE_GUI_GZ); $gzip = [IO.Compression.GzipStream]::new($inStream, [IO.Compression.CompressionMode]::Decompress); $output = [IO.File]::Create($env:OLLIE_GUI_FILE); $gzip.CopyTo($output); $output.Close(); $gzip.Close(); $inStream.Close(); Remove-Item -LiteralPath $env:OLLIE_GUI_GZ -Force"
    if errorlevel 1 goto :gui_failed
)
set "OLLIE_GUI_B64="
start "" "%POWERSHELL_EXE%" -NoLogo -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%"
set "OLLIE_GUI_STARTED=1"

>&2 echo Copying local files...
rem /E copies files and empty directories; /XD .git avoids nested Git metadata.
robocopy "%SOURCE_DIR%" "%WORK_DIR%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /XJ /XD .git /XF upload-gui.ps1 >nul
set "ROBOCOPY_CODE=%ERRORLEVEL%"
if %ROBOCOPY_CODE% GEQ 8 goto :copy_failed

rem If the remote repository did not contain the GUI yet, add the embedded
rem bootstrap now so this same run creates upload-gui.ps1 there.
if "%OLLIE_GUI_FROM_REMOTE%"=="0" (
    copy /Y "%OLLIE_GUI_FILE%" "%WORK_DIR%\upload-gui.ps1" >nul
    if errorlevel 1 goto :gui_failed
)

>&2 echo Creating the commit...
git -C "%WORK_DIR%" add --all
if errorlevel 1 goto :git_failed

git -C "%WORK_DIR%" diff --cached --quiet
if not errorlevel 1 (
    echo No changes to upload.
    set "RESULT=0"
    goto :cleanup
)

git -C "%WORK_DIR%" -c user.name="github-upload-bot" -c user.email="github-upload-bot@users.noreply.github.com" commit -m "%COMMIT_MESSAGE%"
if errorlevel 1 goto :git_failed

>&2 echo Sending changes...
git -C "%WORK_DIR%" -c credential.helper= -c credential.username=x-access-token push origin "HEAD:%BRANCH%" >nul 2>&1
if errorlevel 1 goto :push_failed

echo Upload complete.
set "RESULT=0"
goto :cleanup

:clone_failed
>&2 echo ERROR: clone failed. Check the repository, branch, and token permissions.
set "RESULT=1"
goto :cleanup

:copy_failed
>&2 echo ERROR: Robocopy failed with exit code %ROBOCOPY_CODE%.
set "RESULT=1"
goto :cleanup

:gui_failed
>&2 echo ERROR: the GUI module could not be prepared.
set "RESULT=1"
goto :cleanup

:git_failed
>&2 echo ERROR: Git could not stage or commit the files.
set "RESULT=1"
goto :cleanup

:push_failed
>&2 echo ERROR: push failed. Check token permissions and branch protection.
set "RESULT=1"
goto :cleanup

:cleanup
set "GIT_ASKPASS="
set "GIT_TERMINAL_PROMPT="
if defined ASKPASS_FILE if exist "%ASKPASS_FILE%" del /f /q "%ASKPASS_FILE%" >nul 2>&1
if defined WORK_DIR if exist "%WORK_DIR%" rmdir /s /q "%WORK_DIR%" >nul 2>&1
if defined OLLIE_GUI_GZ if exist "%OLLIE_GUI_GZ%" del /f /q "%OLLIE_GUI_GZ%" >nul 2>&1
if "%OLLIE_GUI_STARTED%"=="0" if defined OLLIE_GUI_FILE if exist "%OLLIE_GUI_FILE%" del /f /q "%OLLIE_GUI_FILE%" >nul 2>&1
if not defined RESULT set "RESULT=1"

echo.
if "%RESULT%"=="0" (
    echo Finished successfully.
) else (
    echo Finished with error code %RESULT%.
)
pause
endlocal & exit /b %RESULT%
