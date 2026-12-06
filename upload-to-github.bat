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
rem Every upload goes to this branch; it is created remotely when absent.
set "BRANCH=bob"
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
git -c credential.helper= -c credential.username=x-access-token clone --single-branch -- "%REMOTE_URL%" "%WORK_DIR%" >nul 2>&1
if errorlevel 1 goto :clone_failed

rem Fetch the requested branch when it exists; otherwise create it locally.
git -C "%WORK_DIR%" fetch origin "refs/heads/%BRANCH%:refs/remotes/origin/%BRANCH%" >nul 2>&1
if errorlevel 1 goto :create_branch

git -C "%WORK_DIR%" checkout -B "%BRANCH%" "origin/%BRANCH%" >nul 2>&1
if errorlevel 1 goto :branch_failed
goto :branch_ready

:create_branch
git -C "%WORK_DIR%" checkout -b "%BRANCH%" >nul 2>&1
if errorlevel 1 goto :branch_failed

:branch_ready
>&2 echo Loading the GUI module...
if exist "%WORK_DIR%\upload-gui.ps1" (
    findstr /C:"GUI_BUILD=3" "%WORK_DIR%\upload-gui.ps1" >nul 2>&1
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
rem /E copies files and empty directories. Exclude the source repository's
rem metadata explicitly; copying .git into the temporary clone causes code 11.
set "COPY_SOURCE=%SOURCE_DIR%"
set "COPY_DEST=%WORK_DIR%"
robocopy "%SOURCE_DIR%" "%WORK_DIR%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /XJ /XD "%SOURCE_DIR%\.git" .git /XF upload-gui.ps1 >nul
set "ROBOCOPY_CODE=%ERRORLEVEL%"
if %ROBOCOPY_CODE% GEQ 8 (
    >&2 echo Robocopy returned %ROBOCOPY_CODE%; some source files may be locked.
    choice /C YN /N /M "Close programs using source files and retry? [Y/N]: "
    if errorlevel 2 goto :copy_failed
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseLockers -CloseRoot "%SOURCE_DIR%" -ExcludeFile "%~f0"
    if errorlevel 1 goto :copy_failed
    >&2 echo Retrying with the PowerShell copy path...
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$source = [IO.Path]::GetFullPath($env:COPY_SOURCE); $destination = [IO.Path]::GetFullPath($env:COPY_DEST); $items = Get-ChildItem -LiteralPath $source -Force -Recurse -ErrorAction Stop; foreach ($item in $items) { $relative = $item.FullName.Substring($source.Length).TrimStart('\'); $parts = $relative -split '\\'; if ($item.Name -eq '.git' -or $item.Name -eq 'upload-gui.ps1' -or $parts -contains '.git') { continue }; $target = Join-Path $destination $relative; if ($item.PSIsContainer) { [void][IO.Directory]::CreateDirectory($target) } else { [void][IO.Directory]::CreateDirectory((Split-Path -Parent $target)); Copy-Item -LiteralPath $item.FullName -Destination $target -Force -ErrorAction Stop } }"
    if errorlevel 1 goto :copy_failed
)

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
>&2 echo ERROR: file copy failed after Robocopy exit code %ROBOCOPY_CODE%.
set "RESULT=1"
goto :cleanup

:gui_failed
>&2 echo ERROR: the GUI module could not be prepared.
set "RESULT=1"
goto :cleanup

:branch_failed
>&2 echo ERROR: branch bob could not be prepared.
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
