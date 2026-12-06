@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Copies the contents of a local directory into a GitHub repository,
rem creates one commit, and pushes it to the selected branch.
rem
rem The token is never placed in the repository URL or in this file.
rem Set it in the current cmd session before running:
rem   set "GITHUB_TOKEN=ghp_..."
rem
rem Usage:
rem   upload-to-github.bat "C:\path\to\folder" "owner/repository" [branch] [commit message]
rem   upload-to-github.bat "C:\path\to\folder" "https://github.com/owner/repository.git" [branch] [commit message]

if "%~1"=="" goto :usage
if "%~2"=="" goto :usage

set "SOURCE_DIR=%~f1"
set "REPO_INPUT=%~2"
set "BRANCH=%~3"
if not defined BRANCH set "BRANCH=main"
set "COMMIT_MESSAGE=%~4"
if not defined COMMIT_MESSAGE set "COMMIT_MESSAGE=Upload files from %~nx1"

if not defined GITHUB_TOKEN (
    >&2 echo ERROR: the GITHUB_TOKEN environment variable is not set.
    >&2 echo Set it in this cmd session and run the script again.
    exit /b 2
)

if not exist "%SOURCE_DIR%\." (
    >&2 echo ERROR: source directory does not exist: "%SOURCE_DIR%"
    exit /b 2
)

where git >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: Git was not found in PATH.
    exit /b 2
)

where robocopy >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: Robocopy was not found in PATH.
    exit /b 2
)

rem Accept either owner/repository or an HTTPS GitHub URL.
set "REMOTE_URL=%REPO_INPUT%"
if /I not "%REMOTE_URL:~0,19%"=="https://github.com/" set "REMOTE_URL=https://github.com/%REPO_INPUT%"
if /I not "%REMOTE_URL:~-4%"==".git" set "REMOTE_URL=%REMOTE_URL%.git"

if /I not "%REMOTE_URL:~0,19%"=="https://github.com/" (
    >&2 echo ERROR: repository must be a GitHub HTTPS URL or owner/repository.
    exit /b 2
)

git check-ref-format --branch "%BRANCH%" >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: invalid branch name: "%BRANCH%"
    exit /b 2
)

set "WORK_DIR=%TEMP%\github-upload-%RANDOM%-%RANDOM%"
set "ASKPASS_FILE=%TEMP%\github-upload-askpass-%RANDOM%-%RANDOM%.cmd"
if exist "%WORK_DIR%" (
    >&2 echo ERROR: temporary work directory already exists: "%WORK_DIR%"
    exit /b 2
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
    exit /b 2
)

set "GIT_ASKPASS=%ASKPASS_FILE%"
set "GIT_TERMINAL_PROMPT=0"

>&2 echo Cloning %REMOTE_URL% branch %BRANCH%...
git -c credential.helper= -c credential.username=x-access-token clone --branch "%BRANCH%" --single-branch -- "%REMOTE_URL%" "%WORK_DIR%"
if errorlevel 1 goto :clone_failed

>&2 echo Copying files from "%SOURCE_DIR%"...
rem /E copies files and empty directories; /XD .git avoids nested Git metadata.
robocopy "%SOURCE_DIR%" "%WORK_DIR%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /XJ /XD .git >nul
set "ROBOCOPY_CODE=%ERRORLEVEL%"
if %ROBOCOPY_CODE% GEQ 8 goto :copy_failed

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

>&2 echo Pushing to %BRANCH%...
git -C "%WORK_DIR%" -c credential.helper= -c credential.username=x-access-token push origin "HEAD:%BRANCH%"
if errorlevel 1 goto :push_failed

echo Upload complete: %REMOTE_URL% [%BRANCH%]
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
if exist "%ASKPASS_FILE%" del /f /q "%ASKPASS_FILE%" >nul 2>&1
if exist "%WORK_DIR%" rmdir /s /q "%WORK_DIR%" >nul 2>&1
if not defined RESULT set "RESULT=1"
endlocal & exit /b %RESULT%

:usage
>&2 echo Usage:
>&2 echo   %~nx0 "C:\path\to\folder" "owner/repository" [branch] [commit message]
>&2 echo.
>&2 echo Before running, set the token only in the current cmd session:
>&2 echo   set "GITHUB_TOKEN=ghp_..."
exit /b 2
