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
rem /E copies files and empty directories. Exclude the source repository's
rem metadata explicitly; copying .git into the temporary clone causes code 11.
set "COPY_SOURCE=%SOURCE_DIR%"
set "COPY_DEST=%WORK_DIR%"
robocopy "%SOURCE_DIR%" "%WORK_DIR%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /XJ /XD "%SOURCE_DIR%\.git" .git /XF upload-gui.ps1 >nul
set "ROBOCOPY_CODE=%ERRORLEVEL%"
if %ROBOCOPY_CODE% GEQ 8 (
    >&2 echo Robocopy returned %ROBOCOPY_CODE%; using the PowerShell copy path...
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
