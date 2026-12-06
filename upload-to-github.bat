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
    copy /Y "%WORK_DIR%\upload-gui.ps1" "%OLLIE_GUI_FILE%" >nul
    if errorlevel 1 goto :gui_failed
    set "OLLIE_GUI_FROM_REMOTE=1"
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
if not exist "%WORK_DIR%\upload-gui.ps1" (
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
